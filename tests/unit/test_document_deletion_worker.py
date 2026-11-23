
from typing import cast
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.db.models.document import Document
from app.db.repositories.document_repository import DocumentRepository
from app.integrations.storage.s3 import S3Storage
from app.workers.document_deletion import DocumentDeletionWorker


def create_document() -> Document:
    return Document(
        id=uuid4(),
        original_filename="policy.pdf",
        storage_key="documents/policy.pdf",
        content_type="application/pdf",
        file_size=1024,
        checksum="a" * 64,
        uploaded_by=uuid4(),
    )


def create_worker(
    db: MagicMock,
    storage: MagicMock,
) -> tuple[DocumentDeletionWorker, MagicMock]:
    repository_mock = MagicMock(spec=DocumentRepository)

    with patch(
        "app.workers.document_deletion.DocumentRepository",
        return_value=repository_mock,
    ):
        worker = DocumentDeletionWorker(
            db=db,
            storage=cast(S3Storage, storage),
        )

    return worker, repository_mock


def test_worker_successfully_deletes_document() -> None:
    db = MagicMock()
    storage = MagicMock()
    document = create_document()

    worker, repository = create_worker(db, storage)
    repository.list_pending_deletion_ids.return_value = [document.id]
    repository.get_pending_deletion_for_update.return_value = document

    successful, failed = worker.process_pending_deletions()

    repository.list_pending_deletion_ids.assert_called_once_with(limit=50)
    repository.get_pending_deletion_for_update.assert_called_once_with(document.id)
    storage.delete_object.assert_called_once_with(document.storage_key)
    repository.delete.assert_called_once_with(document)
    db.commit.assert_called_once()
    db.rollback.assert_not_called()

    assert successful == 1
    assert failed == 0


def test_worker_handles_s3_deletion_failure() -> None:
    db = MagicMock()
    storage = MagicMock()
    document = create_document()

    storage.delete_object.side_effect = RuntimeError("S3 unavailable")

    worker, repository = create_worker(db, storage)
    repository.list_pending_deletion_ids.return_value = [document.id]
    repository.get_pending_deletion_for_update.return_value = document

    successful, failed = worker.process_pending_deletions()

    storage.delete_object.assert_called_once_with(document.storage_key)
    repository.delete.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()

    assert successful == 0
    assert failed == 1


def test_worker_rolls_back_when_database_commit_fails() -> None:
    db = MagicMock()
    storage = MagicMock()
    document = create_document()

    db.commit.side_effect = RuntimeError("Database commit failed")

    worker, repository = create_worker(db, storage)
    repository.list_pending_deletion_ids.return_value = [document.id]
    repository.get_pending_deletion_for_update.return_value = document

    successful, failed = worker.process_pending_deletions()

    storage.delete_object.assert_called_once_with(document.storage_key)
    repository.delete.assert_called_once_with(document)
    db.commit.assert_called_once()
    db.rollback.assert_called_once()

    assert successful == 0
    assert failed == 1


def test_worker_continues_after_one_document_fails() -> None:
    db = MagicMock()
    storage = MagicMock()

    first_document = create_document()
    second_document = create_document()

    storage.delete_object.side_effect = [
        RuntimeError("S3 unavailable"),
        None,
    ]

    worker, repository = create_worker(db, storage)

    repository.list_pending_deletion_ids.return_value = [
        first_document.id,
        second_document.id,
    ]

    repository.get_pending_deletion_for_update.side_effect = [
        first_document,
        second_document,
    ]

    successful, failed = worker.process_pending_deletions()

    assert storage.delete_object.call_count == 2
    assert repository.delete.call_count == 1
    repository.delete.assert_called_once_with(second_document)

    assert db.rollback.call_count == 1
    assert db.commit.call_count == 1

    assert successful == 1
    assert failed == 1


def test_worker_returns_zero_counts_when_no_documents_are_pending() -> None:
    db = MagicMock()
    storage = MagicMock()

    worker, repository = create_worker(db, storage)
    repository.list_pending_deletion_ids.return_value = []

    successful, failed = worker.process_pending_deletions()

    assert successful == 0
    assert failed == 0

    storage.delete_object.assert_not_called()
    repository.delete.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_not_called()


def test_worker_passes_limit_to_repository() -> None:
    db = MagicMock()
    storage = MagicMock()

    worker, repository = create_worker(db, storage)
    repository.list_pending_deletion_ids.return_value = []

    worker.process_pending_deletions(limit=10)

    repository.list_pending_deletion_ids.assert_called_once_with(limit=10)


def test_worker_skips_document_locked_by_another_worker() -> None:
    db = MagicMock()
    storage = MagicMock()
    document = create_document()

    worker, repository = create_worker(db, storage)
    repository.list_pending_deletion_ids.return_value = [document.id]
    repository.get_pending_deletion_for_update.return_value = None

    successful, failed = worker.process_pending_deletions()

    repository.get_pending_deletion_for_update.assert_called_once_with(document.id)
    storage.delete_object.assert_not_called()
    repository.delete.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()

    assert successful == 0
    assert failed == 0
