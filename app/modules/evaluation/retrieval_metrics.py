import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RetrievalMetrics:
    """Ranking and relevance metrics for a single retrieval query."""

    recall_at_k: float
    precision_at_k: float
    reciprocal_rank_at_k: float
    ndcg_at_k: float


def evaluate_retrieval(
    retrieved_chunk_ids: Sequence[str],
    relevance_grades: Mapping[str, int],
    k: int,
) -> RetrievalMetrics:
    """Calculate retrieval metrics for one ranked result list.

    Relevance grades must be non-negative integers:
    0 means irrelevant; positive values represent graded relevance.
    """

    if k < 1:
        raise ValueError("k must be at least 1.")

    if any(not chunk_id.strip() for chunk_id in retrieved_chunk_ids):
        raise ValueError("Retrieved chunk IDs cannot be empty.")

    if len(set(retrieved_chunk_ids)) != len(retrieved_chunk_ids):
        raise ValueError("Retrieved chunk IDs must be unique.")

    if any(not chunk_id.strip() for chunk_id in relevance_grades):
        raise ValueError("Relevance chunk IDs cannot be empty.")

    if any(
        isinstance(grade, bool) or not isinstance(grade, int) or grade < 0
        for grade in relevance_grades.values()
    ):
        raise ValueError("Relevance grades must be non-negative integers.")

    relevant_ids = {
        chunk_id
        for chunk_id, grade in relevance_grades.items()
        if grade > 0
    }

    ranked_ids = list(retrieved_chunk_ids[:k])
    retrieved_relevant = [
        chunk_id for chunk_id in ranked_ids if chunk_id in relevant_ids
    ]

    if not relevant_ids:
        raise ValueError("At least one relevant chunk is required.")

    recall = len(retrieved_relevant) / len(relevant_ids)
    precision = len(retrieved_relevant) / k

    reciprocal_rank = 0.0
    for rank, chunk_id in enumerate(ranked_ids, start=1):
        if chunk_id in relevant_ids:
            reciprocal_rank = 1.0 / rank
            break

    def dcg(chunk_ids: Sequence[str]) -> float:
        score = 0.0

        for rank, chunk_id in enumerate(chunk_ids, start=1):
            relevance = relevance_grades.get(chunk_id, 0)
            gain = float((2**relevance) - 1)
            discount = math.log2(rank + 1)
            score += gain / discount

        return score

    ideal_grades = sorted(
        relevance_grades.values(),
        reverse=True,
    )[:k]

    ideal_dcg = sum(
        (2**grade - 1) / math.log2(rank + 1)
        for rank, grade in enumerate(ideal_grades, start=1)
    )

    ndcg = dcg(ranked_ids) / ideal_dcg if ideal_dcg > 0 else 0.0

    return RetrievalMetrics(
        recall_at_k=recall,
        precision_at_k=precision,
        reciprocal_rank_at_k=reciprocal_rank,
        ndcg_at_k=ndcg,
    )



@dataclass(frozen=True, slots=True)
class EvaluationSummary:
    """Aggregate retrieval metrics across multiple evaluation queries."""

    mean_recall_at_k: float
    mean_precision_at_k: float
    mean_reciprocal_rank_at_k: float
    mean_ndcg_at_k: float
    query_count: int


def aggregate_retrieval_metrics(
    results: Sequence[RetrievalMetrics],
) -> EvaluationSummary:
    """Calculate macro-average retrieval metrics across queries."""

    if not results:
        raise ValueError("At least one evaluation result is required.")

    count = len(results)

    return EvaluationSummary(
        mean_recall_at_k=sum(item.recall_at_k for item in results) / count,
        mean_precision_at_k=sum(item.precision_at_k for item in results) / count,
        mean_reciprocal_rank_at_k=(
            sum(item.reciprocal_rank_at_k for item in results) / count
        ),
        mean_ndcg_at_k=sum(item.ndcg_at_k for item in results) / count,
        query_count=count,
    )

