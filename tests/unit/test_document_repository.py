from datetime import UTC, datetime
from unittest.mock import MagicMock, patch
from uuid import uuid4

from sqlalchemy.sql import Select

from app.db.models.document import Document
from app.db.repositories.document_repository import DocumentRepository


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


def test_request_deletion_marks_document() -> None:
    db = MagicMock()
    repository = DocumentRepository(db)
    document = create_document()

    with patch.object(
        repository,
        "get_by_id",
        return_value=document,
    ):
        result = repository.request_deletion(document.id)

    assert result == document
    assert document.deletion_requested_at is not None
    db.flush.assert_called_once()


def test_request_deletion_returns_none_for_missing_document() -> None:
    db = MagicMock()
    repository = DocumentRepository(db)

    with patch.object(
        repository,
        "get_by_id",
        return_value=None,
    ):
        result = repository.request_deletion(uuid4())

    assert result is None
    db.flush.assert_not_called()


def test_request_deletion_does_not_overwrite_existing_timestamp() -> None:
    db = MagicMock()
    repository = DocumentRepository(db)
    document = create_document()

    existing_timestamp = datetime.now(UTC)
    document.deletion_requested_at = existing_timestamp

    with patch.object(
        repository,
        "get_by_id",
        return_value=document,
    ):
        result = repository.request_deletion(document.id)

    assert result is not None
    assert result.deletion_requested_at == existing_timestamp
    db.flush.assert_not_called()


def test_list_pending_deletions_returns_documents() -> None:
    db = MagicMock()
    repository = DocumentRepository(db)
    documents = [create_document(), create_document()]

    with patch.object(
        db.scalars.return_value,
        "all",
        return_value=documents,
    ):
        result = repository.list_pending_deletions(limit=20)

    assert result == documents
    db.scalars.assert_called_once()


def test_list_accessible_executes_query_excluding_pending_deletions() -> None:
    db = MagicMock()
    repository = DocumentRepository(db)

    db.scalars.return_value.all.return_value = []

    result = repository.list_accessible(user_id=uuid4())

    assert result == []

    statement = db.scalars.call_args.args[0]
    assert isinstance(statement, Select)

    compiled_query = str(statement.compile())
    assert statement.whereclause is not None
    where_clause = str(statement.whereclause.compile())

    assert "deletion_requested_at IS NULL" in compiled_query
    assert "uploaded_by" not in where_clause
    assert "document_permissions.user_id" in where_clause


def test_list_all_executes_query_excluding_pending_deletions() -> None:
    db = MagicMock()
    repository = DocumentRepository(db)

    db.scalars.return_value.all.return_value = []

    result = repository.list_all()

    assert result == []

    statement = db.scalars.call_args.args[0]
    assert isinstance(statement, Select)

    compiled_query = str(statement.compile())

    assert "deletion_requested_at IS NULL" in compiled_query


def test_list_reconciliation_candidate_ids_filters_eligible_states() -> None:
    db = MagicMock()
    repository = DocumentRepository(db)

    db.scalars.return_value.all.return_value = []

    result = repository.list_reconciliation_candidate_ids(limit=10)

    assert result == []

    statement = db.scalars.call_args.args[0]
    assert isinstance(statement, Select)

    compiled_query = str(statement.compile())

    assert "documents.deletion_requested_at IS NULL" in compiled_query
    assert "documents.status IN" in compiled_query
    assert "documents.updated_at <" in compiled_query


def test_get_for_reconciliation_update_uses_skip_locked() -> None:
    db = MagicMock()
    repository = DocumentRepository(db)

    db.scalar.return_value = None

    result = repository.get_for_reconciliation_update(uuid4())

    assert result is None

    statement = db.scalar.call_args.args[0]
    assert isinstance(statement, Select)

    compiled_query = str(statement.compile())

    assert "documents.deletion_requested_at IS NULL" in compiled_query
    assert "FOR UPDATE" in compiled_query
