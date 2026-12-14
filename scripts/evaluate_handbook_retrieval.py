import json
import os
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from app.db.repositories.user_repository import UserRepository
from app.db.session import SessionLocal
from app.modules.evaluation.runner import RetrievalEvaluationRunner
from app.modules.evaluation.schemas import EvaluationDataset
from app.modules.retrieval.service import RetrievalService

DATASET_PATH = Path("data/evaluation/handbook_retrieval.json")
TOP_K = 10
RESULTS_PATH = Path(
    "data/evaluation/results/handbook_retrieval_latest.json"
)


def main() -> None:
    user_id = os.getenv("EVALUATION_USER_ID")

    if not user_id:
        raise RuntimeError(
            "Set the EVALUATION_USER_ID environment variable first."
        )

    parsed_user_id = UUID(user_id)

    if not DATASET_PATH.exists():
        raise FileNotFoundError(
            f"Evaluation dataset not found: {DATASET_PATH}"
        )

    dataset_data = json.loads(
        DATASET_PATH.read_text(encoding="utf-8")
    )
    dataset = EvaluationDataset.model_validate(dataset_data)

    with SessionLocal() as db:
        user = UserRepository(db).get_by_id(parsed_user_id)

        if user is None or not user.is_active:
            raise RuntimeError(
                "Evaluation user was not found or is inactive."
            )

        retrieval_service = RetrievalService(db)
        runner = RetrievalEvaluationRunner(retrieval_service)

        report = runner.run(
            user=user,
            dataset=dataset,
            k=TOP_K,
        )

        print("\n" + "=" * 80)
        print("RETRIEVAL EVALUATION REPORT")
        print("=" * 80)
        
        RESULTS_PATH.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        report_data = {
            "evaluated_at_utc": datetime.now(UTC).isoformat(),
            **asdict(report),
        }

        RESULTS_PATH.write_text(
            json.dumps(report_data, indent=2) + "\n",
            encoding="utf-8",
        )

        print(f"\nJSON report saved to: {RESULTS_PATH}")
        print(f"Dataset: {report.dataset_name}")
        print(f"Total questions: {report.summary.query_count}")
        print(f"Top K: {report.k}")

        for index, result in enumerate(
            report.query_results,
            start=1,
        ):
            metrics = result.metrics

            print("\n" + "-" * 80)
            print(f"QUESTION {index}: {result.question}")
            print("-" * 80)
            print(
                f"Retrieved chunks: {len(result.retrieved_chunk_ids)}"
            )
            print(f"Recall@{TOP_K}: {metrics.recall_at_k:.4f}")
            print(f"Precision@{TOP_K}: {metrics.precision_at_k:.4f}")
            print(
                f"MRR@{TOP_K}: "
                f"{metrics.reciprocal_rank_at_k:.4f}"
            )
            print(f"nDCG@{TOP_K}: {metrics.ndcg_at_k:.4f}")

        summary = report.summary

        print("\n" + "=" * 80)
        print("OVERALL EVALUATION SUMMARY")
        print("=" * 80)
        print(
            f"Mean Recall@{TOP_K}: "
            f"{summary.mean_recall_at_k:.4f}"
        )
        print(
            f"Mean Precision@{TOP_K}: "
            f"{summary.mean_precision_at_k:.4f}"
        )
        print(
            f"Mean MRR@{TOP_K}: "
            f"{summary.mean_reciprocal_rank_at_k:.4f}"
        )
        print(
            f"Mean nDCG@{TOP_K}: "
            f"{summary.mean_ndcg_at_k:.4f}"
        )
        print("=" * 80)


if __name__ == "__main__":
    main()
