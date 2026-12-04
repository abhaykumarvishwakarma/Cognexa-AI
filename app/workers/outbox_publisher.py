import logging

from sqlalchemy.orm import Session

from app.db.repositories.outbox_repository import OutboxEventRepository
from app.integrations.queue.sqs import SQSOperationError, SQSQueue

logger = logging.getLogger(__name__)


class OutboxPublisher:
    """Publishes pending transactional outbox events to SQS."""

    def __init__(
        self,
        db: Session,
        queue: SQSQueue | None = None,
    ) -> None:
        self.repository = OutboxEventRepository(db)
        self.queue = queue if queue is not None else SQSQueue()

    def publish_pending_events(self, limit: int = 10) -> dict[str, int]:
        events = self.repository.claim_pending(limit=limit)

        published = 0
        failed = 0

        for event in events:
            message = {
                "event_id": str(event.id),
                "event_type": event.event_type,
                "aggregate_id": str(event.aggregate_id),
                "payload": event.payload,
            }

            try:
                self.queue.send_message(message)

                if self.repository.mark_published(event.id):
                    published += 1
                else:
                    failed += 1
                    logger.error(
                        "Outbox event disappeared after SQS publish. event_id=%s",
                        event.id,
                    )

            except SQSOperationError as exc:
                failed += 1

                retry_delay = min(30 * (2 ** (event.attempts - 1)), 1800)

                self.repository.release_for_retry(
                    event.id,
                    error=str(exc),
                    retry_delay_seconds=retry_delay,
                )

                logger.exception(
                    "Failed to publish outbox event. event_id=%s retry_delay=%s",
                    event.id,
                    retry_delay,
                )

        return {
            "claimed": len(events),
            "published": published,
            "failed": failed,
        }
