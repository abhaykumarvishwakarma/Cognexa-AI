from dataclasses import dataclass

from app.db.models.user import User
from app.modules.evaluation.retrieval_metrics import (
    EvaluationSummary,
    RetrievalMetrics,
    aggregate_retrieval_metrics,
    evaluate_retrieval,
)
from app.modules.evaluation.schemas import EvaluationDataset
from app.modules.retrieval.service import RetrievalService


@dataclass(frozen=True, slots=True)
class EvaluationQueryResult:
    """Evaluation results for one question."""

    question: str
    retrieved_chunk_ids: list[str]
    metrics: RetrievalMetrics


@dataclass(frozen=True, slots=True)
class RetrievalEvaluationReport:
    """Complete retrieval evaluation report."""

    dataset_name: str
    k: int
    query_results: list[EvaluationQueryResult]
    summary: EvaluationSummary


class RetrievalEvaluationRunner:
    """Evaluate retrieval quality using the production retrieval service."""

    def __init__(self, retrieval_service: RetrievalService) -> None:
        self.retrieval_service = retrieval_service

    def run(
        self,
        user: User,
        dataset: EvaluationDataset,
        k: int = 5,
    ) -> RetrievalEvaluationReport:
        """Run retrieval evaluation against all dataset questions."""

        if k < 1 or k > 1000:
            raise ValueError("k must be between 1 and 1000.")

        query_results: list[EvaluationQueryResult] = []

        for case in dataset.cases:
            retrieved_results = self.retrieval_service.search(
                user=user,
                query=case.question,
                top_k=k,
            )

            retrieved_chunk_ids = [
                result.vector_id for result in retrieved_results
            ]

            metrics = evaluate_retrieval(
                retrieved_chunk_ids=retrieved_chunk_ids,
                relevance_grades=case.relevance_grades,
                k=k,
            )

            query_results.append(
                EvaluationQueryResult(
                    question=case.question,
                    retrieved_chunk_ids=retrieved_chunk_ids,
                    metrics=metrics,
                )
            )

        summary = aggregate_retrieval_metrics(
            [result.metrics for result in query_results]
        )

        return RetrievalEvaluationReport(
            dataset_name=dataset.name,
            k=k,
            query_results=query_results,
            summary=summary,
        )


