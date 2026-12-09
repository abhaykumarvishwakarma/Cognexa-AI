import pytest

from app.modules.evaluation.retrieval_metrics import (
    RetrievalMetrics,
    aggregate_retrieval_metrics,
)


def test_aggregate_retrieval_metrics() -> None:
    results = [
        RetrievalMetrics(
            recall_at_k=1.0,
            precision_at_k=0.5,
            reciprocal_rank_at_k=1.0,
            ndcg_at_k=1.0,
        ),
        RetrievalMetrics(
            recall_at_k=0.5,
            precision_at_k=0.25,
            reciprocal_rank_at_k=0.5,
            ndcg_at_k=0.8,
        ),
    ]

    summary = aggregate_retrieval_metrics(results)

    assert summary.mean_recall_at_k == pytest.approx(0.75)
    assert summary.mean_precision_at_k == pytest.approx(0.375)
    assert summary.mean_reciprocal_rank_at_k == pytest.approx(0.75)
    assert summary.mean_ndcg_at_k == pytest.approx(0.9)
    assert summary.query_count == 2


def test_aggregate_rejects_empty_results() -> None:
    with pytest.raises(ValueError, match="At least one evaluation result"):
        aggregate_retrieval_metrics([])

