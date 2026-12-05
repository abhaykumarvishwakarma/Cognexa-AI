import logging
from uuid import UUID

from sqlalchemy.orm import Session

from app.db.repositories.document_repository import (
    DEFAULT_STALE_PROCESSING_MINUTES,
    DocumentRepository,
)
from app.db.repositories.outbox_repository import OutboxEventRepository

logger = logging.getLogger(__name__)

INGESTION_EVENT_TYPE = "document.ingestion_requested"


class DocumentReconciliationWorker:
    """Recreates missing ingestion outbox events for eligible documents."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.document_repository = DocumentRepository(db)
        self.outbox_repository = OutboxEventRepository(db)

    def reconcile_pending_documents(
        self,
        limit: int = 50,
        stale_after_minutes: int = DEFAULT_STALE_PROCESSING_MINUTES,
    ) -> dict[str, int]:
        """Ensure eligible documents have an ingestion outbox event."""
        document_ids: list[UUID] = (
            self.document_repository.list_reconciliation_candidate_ids(
                limit=limit,
                stale_after_minutes=stale_after_minutes,
            )
        )

        reconciled = 0
        skipped = 0
        failed = 0

        for document_id in document_ids:
            try:
                document = self.document_repository.get_for_reconciliation_update(
                    document_id,
                    stale_after_minutes=stale_after_minutes,
                )

                if document is None:
                    self.db.rollback()
                    skipped += 1
                    continue

                if self.outbox_repository.exists_for_aggregate(
                    INGESTION_EVENT_TYPE,
                    document.id,
                ):
                    self.db.rollback()
                    skipped += 1
                    continue

                self.outbox_repository.create(
                    event_type=INGESTION_EVENT_TYPE,
                    aggregate_id=document.id,
                    payload={"document_id": str(document.id)},
                )
                self.db.commit()
                reconciled += 1

                logger.info(
                    "Reconciliation created missing ingestion event. "
                    "document_id=%s status=%s",
                    document.id,
                    document.status.value,
                )

            except Exception:
                self.db.rollback()
                failed += 1

                logger.exception(
                    "Document reconciliation failed. document_id=%s",
                    document_id,
                )

        return {
            "candidates": len(document_ids),
            "reconciled": reconciled,
            "skipped": skipped,
            "failed": failed,
        }
