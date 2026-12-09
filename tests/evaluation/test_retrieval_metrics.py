import pytest

from app.modules.evaluation.retrieval_metrics import evaluate_retrieval


def test_retrieval_metrics_for_perfect_ranking() -> None:
    metrics = evaluate_retrieval(
        retrieved_chunk_ids=["A", "B", "C"],
        relevance_grades={"A": 1, "B": 1, "C": 1},
        k=3,
    )

    assert metrics.recall_at_k == 1.0
    assert metrics.precision_at_k == 1.0
    assert metrics.reciprocal_rank_at_k == 1.0
    assert metrics.ndcg_at_k == pytest.approx(1.0)


def test_retrieval_metrics_for_partial_recall() -> None:
    metrics = evaluate_retrieval(
        retrieved_chunk_ids=["A", "X", "B"],
        relevance_grades={"A": 1, "B": 1, "C": 1},
        k=3,
    )

    assert metrics.recall_at_k == pytest.approx(2 / 3)
    assert metrics.precision_at_k == pytest.approx(2 / 3)
    assert metrics.reciprocal_rank_at_k == 1.0


def test_reciprocal_rank_uses_first_relevant_result() -> None:
    metrics = evaluate_retrieval(
        retrieved_chunk_ids=["X", "Y", "A", "B"],
        relevance_grades={"A": 1, "B": 1},
        k=4,
    )

    assert metrics.reciprocal_rank_at_k == pytest.approx(1 / 3)


def test_metrics_support_graded_relevance() -> None:
    metrics = evaluate_retrieval(
        retrieved_chunk_ids=["A", "B", "C"],
        relevance_grades={"A": 3, "B": 1, "C": 2},
        k=3,
    )

    assert metrics.ndcg_at_k == pytest.approx(0.9721212)
    assert metrics.recall_at_k == 1.0


def test_precision_uses_k_when_fewer_results_are_returned() -> None:
    metrics = evaluate_retrieval(
        retrieved_chunk_ids=["A"],
        relevance_grades={"A": 1, "B": 1},
        k=5,
    )

    assert metrics.precision_at_k == pytest.approx(1 / 5)
    assert metrics.recall_at_k == pytest.approx(1 / 2)


@pytest.mark.parametrize("k", [0, -1])
def test_rejects_invalid_k(k: int) -> None:
    with pytest.raises(ValueError, match="k must be at least 1"):
        evaluate_retrieval(
            retrieved_chunk_ids=["A"],
            relevance_grades={"A": 1},
            k=k,
        )


def test_rejects_duplicate_retrieved_chunk_ids() -> None:
    with pytest.raises(ValueError, match="must be unique"):
        evaluate_retrieval(
            retrieved_chunk_ids=["A", "A"],
            relevance_grades={"A": 1},
            k=2,
        )


def test_rejects_negative_relevance_grade() -> None:
    with pytest.raises(ValueError, match="non-negative integers"):
        evaluate_retrieval(
            retrieved_chunk_ids=["A"],
            relevance_grades={"A": -1},
            k=1,
        )


def test_rejects_empty_relevance_dataset() -> None:
    with pytest.raises(ValueError, match="At least one relevant chunk"):
        evaluate_retrieval(
            retrieved_chunk_ids=["A"],
            relevance_grades={"A": 0},
            k=1,
        )
