from unittest.mock import MagicMock, patch
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError

from app.db.models.document import Document, DocumentStatus
from app.db.repositories.document_repository import DocumentRepository
from app.db.repositories.outbox_repository import OutboxEventRepository
from app.workers.document_reconciliation import DocumentReconciliationWorker


def create_document(status: DocumentStatus = DocumentStatus.UPLOADED) -> Document:
    return Document(
        id=uuid4(),
        original_filename="reconciliation-test.pdf",
        storage_key=f"documents/{uuid4().hex}.pdf",
        content_type="application/pdf",
        file_size=1024,
        checksum="a" * 64,
        uploaded_by=uuid4(),
        status=status,
    )


def create_worker() -> tuple[
    DocumentReconciliationWorker,
    MagicMock,
    MagicMock,
    MagicMock,
]:
    db = MagicMock()
    document_repository = MagicMock(spec=DocumentRepository)
    outbox_repository = MagicMock(spec=OutboxEventRepository)

    with (
        patch(
            "app.workers.document_reconciliation.DocumentRepository",
            return_value=document_repository,
        ),
        patch(
            "app.workers.document_reconciliation.OutboxEventRepository",
            return_value=outbox_repository,
        ),
    ):
        worker = DocumentReconciliationWorker(db)

    return worker, db, document_repository, outbox_repository


def test_reconcile_creates_missing_ingestion_event() -> None:
    worker, db, document_repository, outbox_repository = create_worker()
    document = create_document()

    document_repository.list_reconciliation_candidate_ids.return_value = [
        document.id
    ]
    document_repository.get_for_reconciliation_update.return_value = document
    outbox_repository.exists_for_aggregate.return_value = False

    result = worker.reconcile_pending_documents(
        limit=10,
        stale_after_minutes=15,
    )

    assert result == {
        "candidates": 1,
        "reconciled": 1,
        "skipped": 0,
        "failed": 0,
    }

    document_repository.list_reconciliation_candidate_ids.assert_called_once_with(
        limit=10,
        stale_after_minutes=15,
    )
    document_repository.get_for_reconciliation_update.assert_called_once_with(
        document.id,
        stale_after_minutes=15,
    )
    outbox_repository.exists_for_aggregate.assert_called_once_with(
        "document.ingestion_requested",
        document.id,
    )
    outbox_repository.create.assert_called_once_with(
        event_type="document.ingestion_requested",
        aggregate_id=document.id,
        payload={"document_id": str(document.id)},
    )
    db.commit.assert_called_once()
    db.rollback.assert_not_called()


def test_reconcile_skips_document_with_existing_event() -> None:
    worker, db, document_repository, outbox_repository = create_worker()
    document = create_document(status=DocumentStatus.FAILED)

    document_repository.list_reconciliation_candidate_ids.return_value = [
        document.id
    ]
    document_repository.get_for_reconciliation_update.return_value = document
    outbox_repository.exists_for_aggregate.return_value = True

    result = worker.reconcile_pending_documents()

    assert result == {
        "candidates": 1,
        "reconciled": 0,
        "skipped": 1,
        "failed": 0,
    }

    outbox_repository.create.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_reconcile_skips_locked_or_ineligible_document() -> None:
    worker, db, document_repository, outbox_repository = create_worker()

    document_repository.list_reconciliation_candidate_ids.return_value = [
        uuid4()
    ]
    document_repository.get_for_reconciliation_update.return_value = None

    result = worker.reconcile_pending_documents()

    assert result == {
        "candidates": 1,
        "reconciled": 0,
        "skipped": 1,
        "failed": 0,
    }

    outbox_repository.exists_for_aggregate.assert_not_called()
    outbox_repository.create.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_reconcile_continues_after_one_document_fails() -> None:
    worker, db, document_repository, outbox_repository = create_worker()
    first_document = create_document()
    second_document = create_document()

    document_repository.list_reconciliation_candidate_ids.return_value = [
        first_document.id,
        second_document.id,
    ]
    document_repository.get_for_reconciliation_update.side_effect = [
        SQLAlchemyError("lock failed"),
        second_document,
    ]
    outbox_repository.exists_for_aggregate.return_value = False

    result = worker.reconcile_pending_documents()

    assert result == {
        "candidates": 2,
        "reconciled": 1,
        "skipped": 0,
        "failed": 1,
    }

    outbox_repository.create.assert_called_once_with(
        event_type="document.ingestion_requested",
        aggregate_id=second_document.id,
        payload={"document_id": str(second_document.id)},
    )
    db.commit.assert_called_once()
    db.rollback.assert_called_once()


def test_reconcile_returns_zero_counts_when_no_candidates() -> None:
    worker, db, document_repository, outbox_repository = create_worker()

    document_repository.list_reconciliation_candidate_ids.return_value = []

    result = worker.reconcile_pending_documents()

    assert result == {
        "candidates": 0,
        "reconciled": 0,
        "skipped": 0,
        "failed": 0,
    }

    document_repository.get_for_reconciliation_update.assert_not_called()
    outbox_repository.exists_for_aggregate.assert_not_called()
    outbox_repository.create.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_not_called()
