from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.db.repositories.outbox_repository import OutboxEventRepository
from app.integrations.queue.sqs import SQSOperationError, SQSQueue
from app.workers.outbox_publisher import OutboxPublisher


@pytest.fixture
def publisher() -> OutboxPublisher:
    instance = OutboxPublisher.__new__(OutboxPublisher)
    instance.repository = cast(OutboxEventRepository, MagicMock())
    instance.queue = cast(SQSQueue, MagicMock())
    return instance


def create_event(attempts: int = 1) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        event_type="document.ingestion_requested",
        aggregate_id=uuid4(),
        payload={"document_id": str(uuid4())},
        attempts=attempts,
    )


def test_publish_pending_events_success(publisher: OutboxPublisher) -> None:
    event = create_event()
    cast(Any, publisher.repository).claim_pending.return_value = [event]
    cast(Any, publisher.repository).mark_published.return_value = True

    result = publisher.publish_pending_events(limit=5)

    assert result == {"claimed": 1, "published": 1, "failed": 0}
    cast(Any, publisher.repository).claim_pending.assert_called_once_with(limit=5)
    cast(Any, publisher.queue).send_message.assert_called_once_with(
        {
            "event_id": str(event.id),
            "event_type": event.event_type,
            "aggregate_id": str(event.aggregate_id),
            "payload": event.payload,
        }
    )
    cast(Any, publisher.repository).mark_published.assert_called_once_with(event.id)
    cast(Any, publisher.repository).release_for_retry.assert_not_called()


def test_publish_pending_events_releases_failed_event(
    publisher: OutboxPublisher,
) -> None:
    event = create_event(attempts=1)
    cast(Any, publisher.repository).claim_pending.return_value = [event]
    cast(Any, publisher.queue).send_message.side_effect = SQSOperationError("SQS unavailable")

    result = publisher.publish_pending_events()

    assert result == {"claimed": 1, "published": 0, "failed": 1}
    cast(Any, publisher.repository).release_for_retry.assert_called_once_with(
        event.id,
        error="SQS unavailable",
        retry_delay_seconds=30,
    )
    cast(Any, publisher.repository).mark_published.assert_not_called()


@pytest.mark.parametrize(
    ("attempts", "expected_delay"),
    [
        (1, 30),
        (2, 60),
        (3, 120),
        (4, 240),
        (5, 480),
        (6, 960),
        (7, 1800),
        (8, 1800),
    ],
)
def test_publish_pending_events_uses_exponential_backoff(
    publisher: OutboxPublisher,
    attempts: int,
    expected_delay: int,
) -> None:
    event = create_event(attempts=attempts)
    cast(Any, publisher.repository).claim_pending.return_value = [event]
    cast(Any, publisher.queue).send_message.side_effect = SQSOperationError("Temporary failure")

    publisher.publish_pending_events()

    assert cast(Any, publisher.repository).release_for_retry.call_args.kwargs[
        "retry_delay_seconds"
    ] == expected_delay


def test_publish_pending_events_handles_missing_event_after_publish(
    publisher: OutboxPublisher,
) -> None:
    event = create_event()
    cast(Any, publisher.repository).claim_pending.return_value = [event]
    cast(Any, publisher.repository).mark_published.return_value = False

    result = publisher.publish_pending_events()

    assert result == {"claimed": 1, "published": 0, "failed": 1}
    cast(Any, publisher.queue).send_message.assert_called_once()
    cast(Any, publisher.repository).release_for_retry.assert_not_called()


def test_publish_pending_events_with_no_pending_events(
    publisher: OutboxPublisher,
) -> None:
    cast(Any, publisher.repository).claim_pending.return_value = []

    result = publisher.publish_pending_events()

    assert result == {"claimed": 0, "published": 0, "failed": 0}
    cast(Any, publisher.queue).send_message.assert_not_called()

