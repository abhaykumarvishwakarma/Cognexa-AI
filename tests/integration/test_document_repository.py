from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete

from app.db.models.document import (
    Document,
    DocumentPermission,
    DocumentPermissionLevel,
)
from app.db.models.user import User
from app.db.repositories.document_repository import DocumentRepository
from app.db.session import SessionLocal
from app.modules.document_management.authorization import (
    DocumentAccessDeniedError,
    DocumentAuthorizationService,
)


def create_test_records(
    user_id: UUID,
    document_ids: list[UUID],
    pending_deletion: list[bool],
) -> None:
    """Create temporary PostgreSQL users, documents, and permissions."""
    with SessionLocal() as db:
        user = User(
            id=user_id,
            email=f"{uuid4().hex}@example.com",
            full_name="Document Integration Test",
            hashed_password="test-password-hash",
        )
        db.add(user)

        documents = [
            Document(
                id=document_id,
                original_filename=f"test-{index}.pdf",
                storage_key=f"integration-tests/{uuid4().hex}.pdf",
                content_type="application/pdf",
                file_size=1024,
                checksum="a" * 64,
                uploaded_by=user_id,
                deletion_requested_at=(datetime.now(UTC) if is_pending else None),
            )
            for index, (document_id, is_pending) in enumerate(
                zip(document_ids, pending_deletion, strict=True)
            )
        ]

        db.add_all(documents)
        db.flush()

        permissions = [
            DocumentPermission(
                document_id=document.id,
                user_id=user_id,
                permission=DocumentPermissionLevel.READ,
                granted_by=user_id,
            )
            for document, is_pending in zip(
                documents,
                pending_deletion,
                strict=True,
            )
            if not is_pending
        ]

        db.add_all(permissions)
        db.commit()


def cleanup_test_records(
    user_id: UUID,
    document_ids: list[UUID],
) -> None:
    """Remove only records created by the current integration test."""
    with SessionLocal() as db:
        db.execute(delete(Document).where(Document.id.in_(document_ids)))
        db.execute(delete(User).where(User.id == user_id))
        db.commit()


def test_document_listings_exclude_pending_deletions() -> None:
    user_id = uuid4()
    active_id = uuid4()
    pending_id = uuid4()
    document_ids = [active_id, pending_id]

    create_test_records(
        user_id,
        document_ids,
        [False, True],
    )

    try:
        with SessionLocal() as db:
            repository = DocumentRepository(db)

            accessible = repository.list_accessible(user_id)
            all_documents = repository.list_all()

            accessible_ids = {document.id for document in accessible}
            all_document_ids = {document.id for document in all_documents}

            assert active_id in accessible_ids
            assert pending_id not in accessible_ids

            assert active_id in all_document_ids
            assert pending_id not in all_document_ids

    finally:
        cleanup_test_records(user_id, document_ids)


def test_pending_deletion_document_rejects_direct_read_access() -> None:
    user_id = uuid4()
    document_id = uuid4()

    create_test_records(
        user_id,
        [document_id],
        [True],
    )

    try:
        with SessionLocal() as db:
            user = db.get(User, user_id)
            assert user is not None

            repository = DocumentRepository(db)
            authorization = DocumentAuthorizationService(repository)

            with pytest.raises(DocumentAccessDeniedError):
                authorization.require_read(user, document_id)

    finally:
        cleanup_test_records(user_id, [document_id])


def test_skip_locked_prevents_two_workers_claiming_same_document() -> None:
    user_id = uuid4()
    document_id = uuid4()

    create_test_records(
        user_id,
        [document_id],
        [True],
    )

    try:
        with SessionLocal() as first_db, SessionLocal() as second_db:
            first_repository = DocumentRepository(first_db)
            second_repository = DocumentRepository(second_db)

            # Worker 1 claims the document and holds its row lock.
            first_claim = first_repository.get_pending_deletion_for_update(document_id)
            assert first_claim is not None

            # Worker 2 must skip the locked document.
            second_claim = second_repository.get_pending_deletion_for_update(document_id)
            assert second_claim is None

            # Release worker 1's lock.
            first_db.rollback()

            # Worker 2 can now claim the document.
            second_claim = second_repository.get_pending_deletion_for_update(document_id)
            assert second_claim is not None
            assert second_claim.id == document_id

            second_db.rollback()

    finally:
        cleanup_test_records(user_id, [document_id])
