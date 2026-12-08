from collections.abc import Generator
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1 import generation as generation_api
from app.core.config import settings
from app.db.dependencies import get_db
from app.db.models.user import User
from app.integrations.llm.groq import LLMProviderError
from app.main import app
from app.modules.auth.dependencies import get_current_user
from app.modules.generation.schemas import (
    CitationReference,
    CitationValidationResult,
)
from app.modules.generation.service import (
    InvalidGeneratedOutputError,
    NoEvidenceFoundError,
)


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    """Create a test client and restore dependency overrides after each test."""

    original_overrides = app.dependency_overrides.copy()
    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    app.dependency_overrides.update(original_overrides)


@pytest.fixture
def authenticated_client(client: TestClient) -> TestClient:
    """Provide a client with mocked authentication and database dependencies."""

    user = MagicMock(spec=User)
    db = MagicMock(spec=Session)

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: db

    return client


@pytest.fixture
def valid_result() -> CitationValidationResult:
    """Build a valid answer with one citation."""

    document_id = str(uuid4())

    return CitationValidationResult(
        answer="Employees receive annual leave according to company policy. [S1]",
        citations=[
            CitationReference(
                source_id="S1",
                document_id=document_id,
                vector_id="vector-1",
                chunk_index=0,
                page_number=1,
            )
        ],
        invalid_citations=[],
        has_citations=True,
        is_valid=True,
    )


def test_generation_endpoint_requires_authentication(
    client: TestClient,
) -> None:
    response = client.post(
        f"{settings.API_V1_PREFIX}/generation/query",
        json={"question": "What is the annual leave policy?"},
    )

    assert response.status_code == 401


def test_generation_endpoint_returns_answer_with_citations(
    authenticated_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    valid_result: CitationValidationResult,
) -> None:
    service = MagicMock()
    service.generate.return_value = valid_result

    monkeypatch.setattr(
        generation_api,
        "GenerationService",
        lambda db: service,
    )

    response = authenticated_client.post(
        f"{settings.API_V1_PREFIX}/generation/query",
        json={
            "question": "What is the annual leave policy?",
            "top_k": 20,
            "max_tokens": 2048,
            "temperature": 0.2,
        },
    )

    assert response.status_code == 200
    body = response.json()

    assert body["answer"] == valid_result.answer
    assert body["has_citations"] is True
    assert len(body["citations"]) == 1
    assert body["citations"][0]["source_id"] == "S1"

    service.generate.assert_called_once()


def test_generation_endpoint_returns_422_without_evidence(
    authenticated_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = MagicMock()
    service.generate.side_effect = NoEvidenceFoundError(
        "No authorized document evidence was found."
    )

    monkeypatch.setattr(
        generation_api,
        "GenerationService",
        lambda db: service,
    )

    response = authenticated_client.post(
        f"{settings.API_V1_PREFIX}/generation/query",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 422
    body = response.json()

    assert body["success"] is False
    assert body["error"]["code"] == "HTTP_ERROR"
    assert body["error"]["message"] == "No authorized document evidence was found."


def test_generation_endpoint_returns_422_for_uncited_refusal(
    authenticated_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = MagicMock()
    service.generate.return_value = CitationValidationResult(
        answer="The available documents do not contain enough information.",
        citations=[],
        invalid_citations=[],
        has_citations=False,
        is_valid=False,
    )

    monkeypatch.setattr(
        generation_api,
        "GenerationService",
        lambda db: service,
    )

    response = authenticated_client.post(
        f"{settings.API_V1_PREFIX}/generation/query",
        json={"question": "What is the capital of France?"},
    )

    assert response.status_code == 422
    body = response.json()

    assert body["success"] is False
    assert body["error"]["code"] == "HTTP_ERROR"
    assert body["error"]["message"] == (
        "The available authorized documents do not contain sufficient evidence "
        "to answer this question."
    )


def test_generation_endpoint_handles_llm_failure(
    authenticated_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = MagicMock()
    service.generate.side_effect = LLMProviderError("Provider unavailable")

    monkeypatch.setattr(
        generation_api,
        "GenerationService",
        lambda db: service,
    )

    response = authenticated_client.post(
        f"{settings.API_V1_PREFIX}/generation/query",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 502
    body = response.json()

    assert body["success"] is False
    assert body["error"]["code"] == "HTTP_ERROR"
    assert body["error"]["message"] == (
        "The language model service could not generate an answer."
    )


def test_generation_endpoint_rejects_invalid_citations(
    authenticated_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = MagicMock()
    service.generate.return_value = CitationValidationResult(
        answer="The leave allowance is 50 days. [S99]",
        citations=[],
        invalid_citations=["S99"],
        has_citations=True,
        is_valid=False,
    )

    monkeypatch.setattr(
        generation_api,
        "GenerationService",
        lambda db: service,
    )

    response = authenticated_client.post(
        f"{settings.API_V1_PREFIX}/generation/query",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 502
    body = response.json()

    assert body["success"] is False
    assert body["error"]["code"] == "HTTP_ERROR"
    assert body["error"]["message"] == (
        "The generated answer contained invalid citations."
    )


def test_generation_endpoint_returns_502_for_invalid_generated_output(
    authenticated_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = MagicMock()
    service.generate.side_effect = InvalidGeneratedOutputError(
        "The LLM generated invalid citations."
    )

    monkeypatch.setattr(
        generation_api,
        "GenerationService",
        lambda db: service,
    )

    response = authenticated_client.post(
        f"{settings.API_V1_PREFIX}/generation/query",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 502

    body = response.json()
    assert body["error"]["message"] == (
        "The generated answer contained invalid or unverifiable output."
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"question": ""},
        {"question": "   "},
        {"question": "Valid question", "top_k": 0},
        {"question": "Valid question", "top_k": 101},
        {"question": "Valid question", "max_tokens": 0},
        {"question": "Valid question", "temperature": 2.1},
    ],
)
def test_generation_endpoint_rejects_invalid_request(
    authenticated_client: TestClient,
    payload: dict[str, object],
) -> None:
    response = authenticated_client.post(
        f"{settings.API_V1_PREFIX}/generation/query",
        json=payload,
    )

    assert response.status_code == 422

