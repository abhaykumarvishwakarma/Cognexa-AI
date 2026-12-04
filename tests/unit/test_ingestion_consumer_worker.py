from typing import Any
from unittest.mock import MagicMock

from app.integrations.queue.sqs import SQSMessage
from app.workers import ingestion_consumer_worker as worker


def test_extend_message_visibility() -> None:
    queue = MagicMock()

    stop_event = MagicMock()
    stop_event.wait.side_effect = [False, True]

    message = SQSMessage(
        message_id="test-message",
        receipt_handle="test-receipt",
        body="{}",
        receive_count=1,
    )

    worker.extend_message_visibility(queue, message, stop_event)

    queue.change_visibility.assert_called_once_with(
        "test-receipt",
        worker.VISIBILITY_TIMEOUT_SECONDS,
    )

def test_process_received_message_closes_database(
    monkeypatch: Any,
) -> None:
    db = MagicMock()
    queue = MagicMock()

    message = SQSMessage(
        message_id="test-message",
        receipt_handle="test-receipt",
        body="{}",
        receive_count=1,
    )

    consumer = MagicMock()
    monkeypatch.setattr(worker, "SessionLocal", lambda: db)
    monkeypatch.setattr(
        worker,
        "SQSIngestionConsumer",
        lambda **kwargs: consumer,
    )

    class FakeThread:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def start(self) -> None:
            pass

        def is_alive(self) -> bool:
            return False

        def join(self, timeout: int) -> None:
            pass

    monkeypatch.setattr(worker, "Thread", FakeThread)

    worker.process_received_message(queue, message)

    consumer.process_message.assert_called_once_with(message)
    db.close.assert_called_once()
    db.rollback.assert_not_called()

def test_process_received_message_rolls_back_on_failure(
    monkeypatch: Any,
) -> None:
    db = MagicMock()
    queue = MagicMock()

    message = SQSMessage(
        message_id="test-message",
        receipt_handle="test-receipt",
        body="{}",
        receive_count=1,
    )

    consumer = MagicMock()
    consumer.process_message.side_effect = RuntimeError("Ingestion failed")

    monkeypatch.setattr(worker, "SessionLocal", lambda: db)
    monkeypatch.setattr(
        worker,
        "SQSIngestionConsumer",
        lambda **kwargs: consumer,
    )

    class FakeThread:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def start(self) -> None:
            pass

        def is_alive(self) -> bool:
            return False

        def join(self, timeout: int) -> None:
            pass

    monkeypatch.setattr(worker, "Thread", FakeThread)

    worker.process_received_message(queue, message)

    db.rollback.assert_called_once()
    db.close.assert_called_once()

    