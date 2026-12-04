import json
import logging
from uuid import UUID

from sqlalchemy.orm import Session

from app.db.models.document import DocumentStatus
from app.db.repositories.document_repository import DocumentRepository
from app.integrations.queue.sqs import SQSMessage, SQSQueue
from app.modules.ingestion.pipeline import DocumentIngestionPipeline

logger = logging.getLogger(__name__)

INGESTION_EVENT_TYPE = "document.ingestion_requested"


class SQSIngestionConsumer:
    """Consumes SQS ingestion events and invokes the document pipeline."""

    def __init__(
        self,
        db: Session,
        queue: SQSQueue | None = None,
        pipeline: DocumentIngestionPipeline | None = None,
    ) -> None:
        self.db = db
        self.queue = queue if queue is not None else SQSQueue()
        self.repository = DocumentRepository(db)
        self.pipeline = (
            pipeline if pipeline is not None else DocumentIngestionPipeline(db)
        )

    def process_message(self, message: SQSMessage) -> bool:
        """Process one message and acknowledge it only when safely handled."""
        try:
            event = json.loads(message.body)
        except (json.JSONDecodeError, TypeError) as exc:
            raise ValueError("SQS message contains invalid JSON.") from exc

        if not isinstance(event, dict):
            raise ValueError("SQS event must be a JSON object.")

        event_type = event.get("event_type")
        if event_type != INGESTION_EVENT_TYPE:
            raise ValueError(f"Unsupported SQS event type: {event_type!r}")

        payload = event.get("payload")
        if not isinstance(payload, dict):
            raise ValueError("SQS event payload must be a JSON object.")

        document_id_value = payload.get("document_id")
        if not isinstance(document_id_value, str):
            raise ValueError("SQS event is missing a valid document_id.")

        try:
            document_id = UUID(document_id_value)
        except ValueError as exc:
            raise ValueError("SQS event contains an invalid document_id.") from exc

        aggregate_id = event.get("aggregate_id")
        if aggregate_id != str(document_id):
            raise ValueError("SQS aggregate_id does not match payload document_id.")

        processed = self.pipeline.process_document(document_id)

        if not processed:
            document = self.repository.get_by_id(document_id)

        # These are terminal states for this particular message.
        # Another worker may already have completed or deleted the document.
        if not processed:
            document = self.repository.get_by_id(document_id)

            if (
                document is None
                or document.status == DocumentStatus.INDEXED
                or document.deletion_requested_at is not None
            ):
                logger.info(
                    "Acknowledging duplicate or obsolete ingestion event. "
                    "document_id=%s",
                    document_id,
                )

            elif document.status == DocumentStatus.PROCESSING:
                raise RuntimeError(
                    f"Document {document_id} is already being processed. "
                    "Message will be retried."
                )

            else:
                raise RuntimeError(
                    f"Document {document_id} was not processed and is still "
                    f"in status {document.status.value}."
                )

        self.queue.delete_message(message.receipt_handle)

        logger.info(
            "Ingestion SQS message acknowledged. document_id=%s processed=%s",
            document_id,
            processed,
        )

        return processed

