import logging

from sqlalchemy.orm import Session

from app.db.repositories.document_repository import DocumentRepository
from app.integrations.storage.s3 import S3Storage

logger = logging.getLogger(__name__)


class DocumentDeletionWorker:
    """Processes pending document deletions from S3 and PostgreSQL."""

    def __init__(
        self,
        db: Session,
        storage: S3Storage | None = None,
    ) -> None:
        self.db = db
        self.repository = DocumentRepository(db)
        self.storage = storage or S3Storage()

    def process_pending_deletions(
        self,
        limit: int = 50,
    ) -> tuple[int, int]:
        """Process pending deletions and return (successful, failed) counts."""
        document_ids = self.repository.list_pending_deletion_ids(limit=limit)

        successful = 0
        failed = 0

        for document_id in document_ids:
            try:
                document = self.repository.get_pending_deletion_for_update(
                    document_id
                )

                if document is None:
                    self.db.rollback()
                    continue

                storage_key = document.storage_key

                # Delete the external object while holding the row lock.
                self.storage.delete_object(storage_key)

                # Delete the database record after S3 succeeds.
                self.repository.delete(document)
                self.db.commit()

                successful += 1

                logger.info(
                    "Document deletion completed. document_id=%s",
                    document_id,
                )

            except Exception:
                self.db.rollback()
                failed += 1

                logger.exception(
                    "Document deletion failed. document_id=%s",
                    document_id,
                )

        return successful, failed
