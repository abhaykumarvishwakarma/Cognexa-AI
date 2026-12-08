from collections.abc import Generator
from datetime import UTC, datetime
from typing import cast
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1 import conversations as conversations_api
from app.core.config import settings
from app.db.dependencies import get_db
from app.db.models.conversation import Conversation
from app.db.models.message import Message
from app.db.models.user import User
from app.integrations.llm.groq import LLMProviderError
from app.main import app
from app.modules.auth.dependencies import get_current_user
from app.modules.conversation.service import ConversationNotFoundError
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
def authenticated_client(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> TestClient:
    """Provide a client with mocked authentication and database dependencies."""
    user = MagicMock(spec=User)
    user.id = uuid4()

    db = MagicMock(spec=Session)
    service = MagicMock()

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: db

    service_factory = MagicMock(return_value=service)
    monkeypatch.setattr(
        conversations_api,
        "ConversationService",
        service_factory,
    )

    return client


@pytest.fixture
def conversation() -> Conversation:
    """Build a conversation ORM object for API responses."""
    now = datetime.now(UTC)

    return Conversation(
        id=uuid4(),
        user_id=uuid4(),
        title="Leave policy discussion",
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def user_message(conversation: Conversation) -> Message:
    """Build a user message ORM object."""
    return Message(
        id=uuid4(),
        conversation_id=conversation.id,
        sequence_number=1,
        role="user",
        content="How many annual leave days are available?",
        citations=[],
        created_at=datetime.now(UTC),
    )


@pytest.fixture
def assistant_message(conversation: Conversation) -> Message:
    """Build an assistant message ORM object."""
    return Message(
        id=uuid4(),
        conversation_id=conversation.id,
        sequence_number=2,
        role="assistant",
        content="Employees receive 20 annual leave days. [S1]",
        citations=[
            {
                "source_id": "S1",
                "document_id": str(uuid4()),
                "vector_id": "vector-1",
                "chunk_index": 0,
                "page_number": 1,
            }
        ],
        created_at=datetime.now(UTC),
    )


def get_service() -> MagicMock:
    """Return the mocked ConversationService factory."""
    return cast(MagicMock, conversations_api.ConversationService)


def test_conversation_endpoint_requires_authentication(
    client: TestClient,
) -> None:
    response = client.post(
        f"{settings.API_V1_PREFIX}/conversations",
        json={"title": "My conversation"},
    )

    assert response.status_code == 401


def test_create_conversation_returns_created_conversation(
    authenticated_client: TestClient,
    conversation: Conversation,
) -> None:
    service = get_service()
    service.return_value.create_conversation.return_value = conversation

    response = authenticated_client.post(
        f"{settings.API_V1_PREFIX}/conversations",
        json={"title": "Leave policy discussion"},
    )

    assert response.status_code == 201
    body = response.json()

    assert body["id"] == str(conversation.id)
    assert body["title"] == "Leave policy discussion"

    service.return_value.create_conversation.assert_called_once()


def test_list_conversations_returns_paginated_results(
    authenticated_client: TestClient,
    conversation: Conversation,
) -> None:
    service = get_service()
    service.return_value.list_conversations.return_value = ([conversation], 1)

    response = authenticated_client.get(
        f"{settings.API_V1_PREFIX}/conversations?limit=10&offset=0"
    )

    assert response.status_code == 200
    body = response.json()

    assert body["total"] == 1
    assert body["limit"] == 10
    assert body["offset"] == 0
    assert len(body["items"]) == 1
    assert body["items"][0]["id"] == str(conversation.id)


def test_get_conversation_returns_conversation_with_messages(
    authenticated_client: TestClient,
    conversation: Conversation,
    user_message: Message,
    assistant_message: Message,
) -> None:
    service = get_service()
    service.return_value.get_conversation.return_value = conversation
    service.return_value.list_messages.return_value = (
        [user_message, assistant_message],
        2,
    )

    response = authenticated_client.get(
        f"{settings.API_V1_PREFIX}/conversations/{conversation.id}"
    )

    assert response.status_code == 200
    body = response.json()

    assert body["id"] == str(conversation.id)
    assert len(body["messages"]) == 2
    assert body["messages"][0]["role"] == "user"
    assert body["messages"][1]["role"] == "assistant"


def test_list_conversation_messages_returns_paginated_results(
    authenticated_client: TestClient,
    conversation: Conversation,
    user_message: Message,
) -> None:
    service = get_service()
    service.return_value.list_messages.return_value = ([user_message], 1)

    response = authenticated_client.get(
        f"{settings.API_V1_PREFIX}/conversations/"
        f"{conversation.id}/messages?limit=20&offset=0"
    )

    assert response.status_code == 200
    body = response.json()

    assert body["total"] == 1
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert len(body["items"]) == 1
    assert body["items"][0]["role"] == "user"


def test_send_message_returns_user_and_assistant_messages(
    authenticated_client: TestClient,
    conversation: Conversation,
    user_message: Message,
    assistant_message: Message,
) -> None:
    service = get_service()
    service.return_value.send_message.return_value = (
        user_message,
        assistant_message,
    )

    response = authenticated_client.post(
        f"{settings.API_V1_PREFIX}/conversations/"
        f"{conversation.id}/messages",
        json={"content": "How many annual leave days are available?"},
    )

    assert response.status_code == 201
    body = response.json()

    assert body["user_message"]["role"] == "user"
    assert body["assistant_message"]["role"] == "assistant"
    assert body["assistant_message"]["citations"][0]["source_id"] == "S1"

    service.return_value.send_message.assert_called_once()


def test_missing_conversation_returns_404(
    authenticated_client: TestClient,
) -> None:
    service = get_service()
    service.return_value.get_conversation.side_effect = (
        ConversationNotFoundError("Conversation not found.")
    )

    response = authenticated_client.get(
        f"{settings.API_V1_PREFIX}/conversations/{uuid4()}"
    )

    assert response.status_code == 404


def test_send_message_returns_422_when_evidence_is_missing(
    authenticated_client: TestClient,
) -> None:
    service = get_service()
    service.return_value.send_message.side_effect = NoEvidenceFoundError(
        "No authorized document evidence was found."
    )

    response = authenticated_client.post(
        f"{settings.API_V1_PREFIX}/conversations/{uuid4()}/messages",
        json={"content": "What is the leave policy?"},
    )

    assert response.status_code == 422


def test_send_message_returns_502_when_llm_fails(
    authenticated_client: TestClient,
) -> None:
    service = get_service()
    service.return_value.send_message.side_effect = LLMProviderError(
        "Provider unavailable"
    )

    response = authenticated_client.post(
        f"{settings.API_V1_PREFIX}/conversations/{uuid4()}/messages",
        json={"content": "What is the leave policy?"},
    )

    assert response.status_code == 502


def test_send_message_returns_502_for_invalid_generated_output(
    authenticated_client: TestClient,
) -> None:
    service = get_service()

    service.return_value.send_message.side_effect = (
        InvalidGeneratedOutputError(
            "The LLM generated invalid citations."
        )
    )

    response = authenticated_client.post(
        f"{settings.API_V1_PREFIX}/conversations/{uuid4()}/messages",
        json={"content": "What is the leave policy?"},
    )

    assert response.status_code == 502

    body = response.json()
    assert body["error"]["message"] == (
        "The generated answer contained invalid or unverifiable output."
    )


def test_delete_conversation_returns_204(
    authenticated_client: TestClient,
) -> None:
    service = get_service()

    response = authenticated_client.delete(
        f"{settings.API_V1_PREFIX}/conversations/{uuid4()}"
    )

    assert response.status_code == 204
    service.return_value.delete_conversation.assert_called_once()


@pytest.mark.parametrize(
    "payload",
    [
        {"content": ""},
        {"content": "   "},
        {"content": "x" * 4001},
    ],
)
def test_send_message_rejects_invalid_request(
    authenticated_client: TestClient,
    payload: dict[str, str],
) -> None:
    response = authenticated_client.post(
        f"{settings.API_V1_PREFIX}/conversations/{uuid4()}/messages",
        json=payload,
    )

    assert response.status_code == 422


def test_create_conversation_rejects_invalid_title(
    authenticated_client: TestClient,
) -> None:
    response = authenticated_client.post(
        f"{settings.API_V1_PREFIX}/conversations",
        json={"title": "x" * 201},
    )

    assert response.status_code == 422

