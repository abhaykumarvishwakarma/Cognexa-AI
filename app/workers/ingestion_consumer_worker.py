import logging
from threading import Event, Thread
from time import sleep

from app.core.config import settings
from app.db.session import SessionLocal
from app.integrations.queue.sqs import SQSMessage, SQSQueue
from app.workers.ingestion_consumer import SQSIngestionConsumer

logger = logging.getLogger(__name__)

VISIBILITY_TIMEOUT_SECONDS = settings.sqs_visibility_timeout_seconds
VISIBILITY_HEARTBEAT_INTERVAL_SECONDS = max(
    1,
    VISIBILITY_TIMEOUT_SECONDS // 2,
)
POLL_ERROR_DELAY_SECONDS = 5


def extend_message_visibility(
    queue: SQSQueue,
    message: SQSMessage,
    stop_event: Event,
) -> None:
    """Extend message visibility periodically during ingestion."""
    while not stop_event.wait(VISIBILITY_HEARTBEAT_INTERVAL_SECONDS):
        try:
            queue.change_visibility(
                message.receipt_handle,
                VISIBILITY_TIMEOUT_SECONDS,
            )
            logger.debug(
                "Extended SQS message visibility. message_id=%s",
                message.message_id,
            )
        except Exception:
            logger.exception(
                "Failed to extend SQS message visibility. message_id=%s",
                message.message_id,
            )


def process_received_message(
    queue: SQSQueue,
    message: SQSMessage,
) -> None:
    """Process one received message with visibility heartbeats."""
    stop_event = Event()

    heartbeat = Thread(
        target=extend_message_visibility,
        args=(queue, message, stop_event),
        daemon=True,
    )

    db = SessionLocal()

    try:
        heartbeat.start()

        consumer = SQSIngestionConsumer(db=db, queue=queue)
        consumer.process_message(message)

    except Exception:
        db.rollback()
        logger.exception(
            "Ingestion message processing failed; message will be retried. "
            "message_id=%s receive_count=%s",
            message.message_id,
            message.receive_count,
        )

    finally:
        stop_event.set()

        if heartbeat.is_alive():
            heartbeat.join(timeout=5)

        db.close()


def run() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    queue = SQSQueue()

    logger.info(
        "SQS ingestion consumer started. visibility_timeout=%s",
        VISIBILITY_TIMEOUT_SECONDS,
    )

    while True:
        try:
            messages = queue.receive_messages()

            for message in messages:
                process_received_message(queue, message)

        except Exception:
            logger.exception("SQS ingestion polling failed.")
            sleep(POLL_ERROR_DELAY_SECONDS)


if __name__ == "__main__":
    run()

