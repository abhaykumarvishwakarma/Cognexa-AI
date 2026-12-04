import logging
import time

from sqlalchemy.exc import SQLAlchemyError

from app.db.session import SessionLocal
from app.workers.outbox_publisher import OutboxPublisher

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 5


def run() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    logger.info("Outbox publisher worker started.")

    while True:
        db = SessionLocal()

        try:
            publisher = OutboxPublisher(db)
            result = publisher.publish_pending_events(limit=10)

            if result["claimed"] > 0:
                logger.info(
                    "Outbox batch processed: claimed=%s published=%s failed=%s",
                    result["claimed"],
                    result["published"],
                    result["failed"],
                )
            else:
                time.sleep(POLL_INTERVAL_SECONDS)

        except SQLAlchemyError:
            logger.exception("Database error in outbox publisher worker.")
            time.sleep(POLL_INTERVAL_SECONDS)

        except Exception:
            logger.exception("Unexpected outbox publisher worker error.")
            time.sleep(POLL_INTERVAL_SECONDS)

        finally:
            db.close()


if __name__ == "__main__":
    run()