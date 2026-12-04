import json
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.db.models.document import DocumentStatus
from app.integrations.queue.sqs import SQSMessage
from app.workers.ingestion_consumer import SQSIngestionConsumer


@pytest.fixture
def consumer_components() -> dict[str, Any]:
    db = MagicMock(spec=Session)
    queue = MagicMock()
    pipeline = MagicMock()

    document_id = uuid4()

    event = {
        "event_id": str(uuid4()),
        "event_type": "document.ingestion_requested",
        "aggregate_id": str(document_id),
        "payload": {"document_id": str(document_id)},
    }

    message = SQSMessage(
        message_id="test-message-id",
        receipt_handle="test-receipt-handle",
        body=json.dumps(event),
        receive_count=1,
    )

    consumer = SQSIngestionConsumer(
        db=db,
        queue=queue,
        pipeline=pipeline,
    )

    consumer.repository = MagicMock()

    return {
        "consumer": consumer,
        "queue": queue,
        "pipeline": pipeline,
        "repository": consumer.repository,
        "message": message,
        "document_id": document_id,
    }


def test_process_message_success(
    consumer_components: dict[str, Any],
) -> None:
    components = consumer_components
    components["pipeline"].process_document.return_value = True

    result = components["consumer"].process_message(components["message"])

    assert result is True

    components["pipeline"].process_document.assert_called_once_with(
        components["document_id"]
    )
    components["queue"].delete_message.assert_called_once_with(
        "test-receipt-handle"
    )


def test_process_message_invalid_json(
    consumer_components: dict[str, Any],
) -> None:
    components = consumer_components

    invalid_message = SQSMessage(
        message_id="invalid-message-id",
        receipt_handle="invalid-receipt-handle",
        body="{invalid-json",
        receive_count=1,
    )

    with pytest.raises(ValueError, match="invalid JSON"):
        components["consumer"].process_message(invalid_message)

    components["pipeline"].process_document.assert_not_called()
    components["queue"].delete_message.assert_not_called()


def test_process_message_unsupported_event(
    consumer_components: dict[str, Any],
) -> None:
    components = consumer_components
    document_id = components["document_id"]

    event = {
        "event_id": str(uuid4()),
        "event_type": "document.deleted",
        "aggregate_id": str(document_id),
        "payload": {"document_id": str(document_id)},
    }

    unsupported_message = SQSMessage(
        message_id="unsupported-message-id",
        receipt_handle="unsupported-receipt-handle",
        body=json.dumps(event),
        receive_count=1,
    )

    with pytest.raises(ValueError, match="Unsupported SQS event type"):
        components["consumer"].process_message(unsupported_message)

    components["pipeline"].process_document.assert_not_called()
    components["queue"].delete_message.assert_not_called()


def test_process_message_acknowledges_already_indexed_document(
    consumer_components: dict[str, Any],
) -> None:
    components = consumer_components
    components["pipeline"].process_document.return_value = False

    document = MagicMock()
    document.status = DocumentStatus.INDEXED
    document.deletion_requested_at = None

    components["repository"].get_by_id.return_value = document

    result = components["consumer"].process_message(components["message"])

    assert result is False
    components["queue"].delete_message.assert_called_once_with(
        "test-receipt-handle"
    )


def test_process_message_retries_document_already_processing(
    consumer_components: dict[str, Any],
) -> None:
    components = consumer_components
    components["pipeline"].process_document.return_value = False

    document = MagicMock()
    document.status = DocumentStatus.PROCESSING
    document.deletion_requested_at = None

    components["repository"].get_by_id.return_value = document

    with pytest.raises(RuntimeError, match="already being processed"):
        components["consumer"].process_message(components["message"])

    components["queue"].delete_message.assert_not_called()


def test_process_message_does_not_acknowledge_pipeline_failure(
    consumer_components: dict[str, Any],
) -> None:
    components = consumer_components
    components["pipeline"].process_document.side_effect = RuntimeError(
        "Embedding service unavailable"
    )

    with pytest.raises(RuntimeError, match="Embedding service unavailable"):
        components["consumer"].process_message(components["message"])

    components["queue"].delete_message.assert_not_called()


