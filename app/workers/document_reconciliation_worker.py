import logging
import signal
from threading import Event
from types import FrameType
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from app.db.repositories.document_repository import DEFAULT_STALE_PROCESSING_MINUTES
from app.db.session import SessionLocal
from app.workers.document_reconciliation import DocumentReconciliationWorker

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 60
BATCH_SIZE = 50


def run_iteration() -> dict[str, int]:
    """Run one reconciliation pass with a dedicated database session."""
    db = SessionLocal()

    try:
        worker = DocumentReconciliationWorker(db)
        return worker.reconcile_pending_documents(
            limit=BATCH_SIZE,
            stale_after_minutes=DEFAULT_STALE_PROCESSING_MINUTES,
        )
    finally:
        db.close()


def _install_shutdown_handlers(shutdown_event: Event) -> dict[int, Any]:
    def handle_shutdown(signum: int, frame: FrameType | None) -> None:
        shutdown_event.set()

    handlers: dict[int, Any] = {}

    for signum in (signal.SIGINT, signal.SIGTERM):
        try:
            handlers[signum] = signal.signal(signum, handle_shutdown)
        except (OSError, ValueError):
            logger.debug("Unable to install signal handler. signal=%s", signum)

    return handlers


def _restore_shutdown_handlers(handlers: dict[int, Any]) -> None:
    for signum, handler in handlers.items():
        try:
            signal.signal(signum, handler)
        except (OSError, ValueError):
            logger.debug("Unable to restore signal handler. signal=%s", signum)


def run(
    stop_event: Event | None = None,
    poll_interval_seconds: float = POLL_INTERVAL_SECONDS,
) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    shutdown_event = stop_event if stop_event is not None else Event()
    handlers = _install_shutdown_handlers(shutdown_event)

    logger.info("Document reconciliation worker started.")

    try:
        while not shutdown_event.is_set():
            try:
                result = run_iteration()

                if result["reconciled"] or result["failed"]:
                    logger.info(
                        "Document reconciliation batch processed: "
                        "candidates=%s reconciled=%s skipped=%s failed=%s",
                        result["candidates"],
                        result["reconciled"],
                        result["skipped"],
                        result["failed"],
                    )

                if result["reconciled"] == 0:
                    shutdown_event.wait(poll_interval_seconds)

            except SQLAlchemyError:
                logger.exception("Database error in document reconciliation worker.")
                shutdown_event.wait(poll_interval_seconds)

            except Exception:
                logger.exception("Unexpected document reconciliation worker error.")
                shutdown_event.wait(poll_interval_seconds)

    except KeyboardInterrupt:
        logger.info("Document reconciliation worker interrupted.")

    finally:
        _restore_shutdown_handlers(handlers)
        logger.info("Document reconciliation worker stopped.")


if __name__ == "__main__":
    run()
