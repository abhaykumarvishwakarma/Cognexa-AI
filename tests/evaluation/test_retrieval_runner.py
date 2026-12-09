from types import SimpleNamespace
from typing import cast
from unittest.mock import MagicMock

import pytest

from app.db.models.user import User
from app.integrations.vectorstores.pinecone import VectorSearchResult
from app.modules.evaluation.runner import RetrievalEvaluationRunner
from app.modules.evaluation.schemas import EvaluationCase, EvaluationDataset


def create_result(vector_id: str) -> VectorSearchResult:
    return VectorSearchResult(
        vector_id=vector_id,
        document_id="document-1",
        chunk_index=0,
        page_number=1,
        content="Evaluation test content.",
        token_count=10,
        score=0.95,
    )


def test_runner_evaluates_all_dataset_questions() -> None:
    retrieval_service = MagicMock()

    retrieval_service.search.side_effect = [
        [create_result("chunk-A"), create_result("chunk-B")],
        [create_result("chunk-C")],
    ]

    runner = RetrievalEvaluationRunner(retrieval_service)

    user = cast(User, SimpleNamespace(id="user-1"))

    dataset = EvaluationDataset(
        name="HR Policy Evaluation",
        cases=[
            EvaluationCase(
                question="What is the annual leave entitlement?",
                relevance_grades={"chunk-A": 1, "chunk-B": 1},
            ),
            EvaluationCase(
                question="What is the remote working policy?",
                relevance_grades={"chunk-C": 1},
            ),
        ],
    )

    report = runner.run(user=user, dataset=dataset, k=5)

    assert report.dataset_name == "HR Policy Evaluation"
    assert report.k == 5
    assert len(report.query_results) == 2

    assert report.query_results[0].retrieved_chunk_ids == [
        "chunk-A",
        "chunk-B",
    ]

    assert report.query_results[0].metrics.recall_at_k == 1.0
    assert report.query_results[1].metrics.recall_at_k == 1.0

    assert report.summary.query_count == 2
    assert report.summary.mean_recall_at_k == 1.0

    assert retrieval_service.search.call_count == 2


def test_runner_passes_authenticated_user_to_retrieval() -> None:
    retrieval_service = MagicMock()
    retrieval_service.search.return_value = [create_result("chunk-A")]

    runner = RetrievalEvaluationRunner(retrieval_service)

    user = cast(User, SimpleNamespace(id="user-1"))

    dataset = EvaluationDataset(
        name="Authorization Test",
        cases=[
            EvaluationCase(
                question="Find the policy.",
                relevance_grades={"chunk-A": 1},
            )
        ],
    )

    runner.run(user=user, dataset=dataset, k=3)

    retrieval_service.search.assert_called_once_with(
        user=user,
        query="Find the policy.",
        top_k=3,
    )


def test_runner_rejects_invalid_k() -> None:
    runner = RetrievalEvaluationRunner(MagicMock())

    dataset = EvaluationDataset(
        name="Invalid K Test",
        cases=[
            EvaluationCase(
                question="Find the policy.",
                relevance_grades={"chunk-A": 1},
            )
        ],
    )

    with pytest.raises(ValueError, match="k must be between 1 and 1000"):
        runner.run(
            user=cast(User, SimpleNamespace(id="user-1")),
            dataset=dataset,
            k=0,
        )

    runner.retrieval_service.search.assert_not_called()


def test_evaluation_case_rejects_no_relevant_chunks() -> None:
    with pytest.raises(ValueError, match="At least one relevant chunk"):
        EvaluationCase(
            question="Find the policy.",
            relevance_grades={"chunk-A": 0},
        )


def test_evaluation_dataset_rejects_empty_cases() -> None:
    with pytest.raises(ValueError):
        EvaluationDataset(
            name="Empty Dataset",
            cases=[],
        )

