from unittest.mock import MagicMock
from uuid import uuid4

from app.db.repositories.outbox_repository import OutboxEventRepository


def test_exists_for_aggregate_returns_true_when_event_exists() -> None:
    db = MagicMock()
    db.scalar.return_value = uuid4()
    repository = OutboxEventRepository(db)
    aggregate_id = uuid4()

    result = repository.exists_for_aggregate(
        "document.ingestion_requested",
        aggregate_id,
    )

    assert result is True

    statement = db.scalar.call_args.args[0]
    compiled_query = str(statement.compile())

    assert "outbox_events.event_type" in compiled_query
    assert "outbox_events.aggregate_id" in compiled_query


def test_exists_for_aggregate_returns_false_when_event_missing() -> None:
    db = MagicMock()
    db.scalar.return_value = None
    repository = OutboxEventRepository(db)

    result = repository.exists_for_aggregate(
        "document.ingestion_requested",
        uuid4(),
    )

    assert result is False
