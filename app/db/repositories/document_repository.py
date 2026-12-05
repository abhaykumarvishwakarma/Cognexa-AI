from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db.models.document import (
    Document,
    DocumentPermission,
    DocumentPermissionLevel,
    DocumentStatus,
)

DEFAULT_STALE_PROCESSING_MINUTES = 30


class DocumentRepository:
    """Database operations for documents and document permissions."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, document: Document) -> Document:
        """Add a document to the current transaction."""
        self.db.add(document)
        self.db.flush()
        return document

    def get_by_id(self, document_id: UUID) -> Document | None:
        """Retrieve a document by its ID."""
        return self.db.get(Document, document_id)

    def get_permission(
        self,
        document_id: UUID,
        user_id: UUID,
    ) -> DocumentPermission | None:
        """Retrieve a user's explicit permission for a document."""
        statement = select(DocumentPermission).where(
            DocumentPermission.document_id == document_id,
            DocumentPermission.user_id == user_id,
        )
        return self.db.scalar(statement)

    def list_accessible(
        self,
        user_id: UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Document]:
        """List documents explicitly shared with a user."""
        statement = (
            select(Document)
            .join(
                DocumentPermission,
                DocumentPermission.document_id == Document.id,
            )
            .where(
                DocumentPermission.user_id == user_id,
                Document.deletion_requested_at.is_(None),
            )
            .order_by(Document.created_at.desc())
            .limit(limit)
            .offset(offset)
        )

        return list(self.db.scalars(statement).all())

    def list_all(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Document]:
        """List all documents. Authorization must be checked by the caller."""
        statement = (
            select(Document)
            .where(Document.deletion_requested_at.is_(None))
            .order_by(Document.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(statement).all())

    def count_accessible(self, user_id: UUID) -> int:
        """Count documents explicitly shared with a user."""
        statement = (
            select(func.count(Document.id))
            .join(
                DocumentPermission,
                DocumentPermission.document_id == Document.id,
            )
            .where(
                DocumentPermission.user_id == user_id,
                Document.deletion_requested_at.is_(None),
            )
        )

        return self.db.scalar(statement) or 0

    def list_accessible_indexed_ids(self, user_id: UUID) -> list[UUID]:
        """Return indexed document IDs explicitly accessible to a user."""
        statement = (
            select(Document.id)
            .join(
                DocumentPermission,
                DocumentPermission.document_id == Document.id,
            )
            .where(
                DocumentPermission.user_id == user_id,
                Document.status == DocumentStatus.INDEXED,
                Document.deletion_requested_at.is_(None),
            )
            .order_by(Document.created_at.desc())
        )

        return list(self.db.scalars(statement).all())

    def list_all_indexed_ids(self) -> list[UUID]:
        """Return all indexed document IDs for organization-wide admin access."""
        statement = (
            select(Document.id)
            .where(
                Document.status == DocumentStatus.INDEXED,
                Document.deletion_requested_at.is_(None),
            )
            .order_by(Document.created_at.desc())
        )

        return list(self.db.scalars(statement).all())

    def count_all(self) -> int:
        """Count all documents that are not pending deletion."""
        statement = select(func.count(Document.id)).where(Document.deletion_requested_at.is_(None))

        return self.db.scalar(statement) or 0

    def grant_permission(
        self,
        document_id: UUID,
        user_id: UUID,
        permission: DocumentPermissionLevel,
        granted_by: UUID,
    ) -> DocumentPermission:
        """Create or update a user's document permission."""
        existing = self.get_permission(document_id, user_id)

        if existing is not None:
            existing.permission = permission
            existing.granted_by = granted_by
            self.db.flush()
            return existing

        document_permission = DocumentPermission(
            document_id=document_id,
            user_id=user_id,
            permission=permission,
            granted_by=granted_by,
        )

        self.db.add(document_permission)
        self.db.flush()
        return document_permission

    def revoke_permission(
        self,
        document_id: UUID,
        user_id: UUID,
    ) -> bool:
        """Remove a user's explicit permission."""
        existing = self.get_permission(document_id, user_id)

        if existing is None:
            return False

        self.db.delete(existing)
        self.db.flush()
        return True

    def request_deletion(self, document_id: UUID) -> Document | None:
        """Mark a document for asynchronous deletion."""
        document = self.get_by_id(document_id)

        if document is None:
            return None

        if document.deletion_requested_at is None:
            from sqlalchemy import func

            document.deletion_requested_at = self.db.scalar(select(func.now()))

            self.db.flush()

        return document

    def list_pending_deletions(self, limit: int = 50) -> list[Document]:
        """Retrieve documents awaiting storage deletion."""
        statement = (
            select(Document)
            .where(Document.deletion_requested_at.is_not(None))
            .order_by(Document.deletion_requested_at.asc())
            .limit(limit)
        )

        return list(self.db.scalars(statement).all())

    def delete(self, document: Document) -> None:
        """Delete a document record from the current transaction."""
        self.db.delete(document)
        self.db.flush()

    def list_pending_deletion_ids(self, limit: int = 50) -> list[UUID]:
        """Retrieve IDs of documents awaiting deletion."""
        statement = (
            select(Document.id)
            .where(Document.deletion_requested_at.is_not(None))
            .order_by(Document.deletion_requested_at.asc())
            .limit(limit)
        )

        return list(self.db.scalars(statement).all())

    def list_reconciliation_candidate_ids(
        self,
        limit: int = 50,
        stale_after_minutes: int = DEFAULT_STALE_PROCESSING_MINUTES,
    ) -> list[UUID]:
        """Return IDs of documents that may need an ingestion event."""
        if not 1 <= limit <= 1000:
            raise ValueError("Limit must be between 1 and 1000.")

        if stale_after_minutes < 1:
            raise ValueError("Stale processing timeout must be positive.")

        stale_before = func.now() - timedelta(minutes=stale_after_minutes)

        statement = (
            select(Document.id)
            .where(
                Document.deletion_requested_at.is_(None),
                or_(
                    Document.status.in_(
                        [
                            DocumentStatus.UPLOADED,
                            DocumentStatus.FAILED,
                        ]
                    ),
                    (
                        Document.status == DocumentStatus.PROCESSING
                    )
                    & (Document.updated_at < stale_before),
                ),
            )
            .order_by(Document.updated_at.asc())
            .limit(limit)
        )

        return list(self.db.scalars(statement).all())

    def get_for_reconciliation_update(
        self,
        document_id: UUID,
        stale_after_minutes: int = DEFAULT_STALE_PROCESSING_MINUTES,
    ) -> Document | None:
        """Lock one reconciliation candidate, skipping rows locked elsewhere."""
        if stale_after_minutes < 1:
            raise ValueError("Stale processing timeout must be positive.")

        stale_before = func.now() - timedelta(minutes=stale_after_minutes)

        statement = (
            select(Document)
            .where(
                Document.id == document_id,
                Document.deletion_requested_at.is_(None),
                or_(
                    Document.status.in_(
                        [
                            DocumentStatus.UPLOADED,
                            DocumentStatus.FAILED,
                        ]
                    ),
                    (
                        Document.status == DocumentStatus.PROCESSING
                    )
                    & (Document.updated_at < stale_before),
                ),
            )
            .with_for_update(skip_locked=True)
        )

        return self.db.scalar(statement)

    def get_pending_deletion_for_update(
        self,
        document_id: UUID,
    ) -> Document | None:
        """Lock one pending document, skipping it if another worker holds its lock."""
        statement = (
            select(Document)
            .where(
                Document.id == document_id,
                Document.deletion_requested_at.is_not(None),
            )
            .with_for_update(skip_locked=True)
        )

        return self.db.scalar(statement)

    def claim_for_processing(
        self,
        document_id: UUID,
        stale_after_minutes: int = DEFAULT_STALE_PROCESSING_MINUTES,
    ) -> Document | None:
        """Atomically claim an eligible or abandoned document."""
        if stale_after_minutes < 1:
            raise ValueError("Stale processing timeout must be positive.")

        stale_before = func.now() - timedelta(minutes=stale_after_minutes)

        statement = (
            select(Document)
            .where(
                Document.id == document_id,
                Document.deletion_requested_at.is_(None),
                or_(
                    Document.status.in_(
                        [
                            DocumentStatus.UPLOADED,
                            DocumentStatus.FAILED,
                        ]
                    ),
                    (
                        Document.status == DocumentStatus.PROCESSING
                    )
                    & (Document.updated_at < stale_before),
                ),
            )
            .with_for_update(skip_locked=True)
        )

        document = self.db.scalar(statement)

        if document is None:
            return None

        document.status = DocumentStatus.PROCESSING
        self.db.flush()

        return document

    def get_for_indexing_update(self, document_id: UUID) -> Document | None:
        """Lock a processing document if deletion has not been requested."""
        statement = (
            select(Document)
            .where(
                Document.id == document_id,
                Document.status == DocumentStatus.PROCESSING,
                Document.deletion_requested_at.is_(None),
            )
            .with_for_update(skip_locked=True)
        )

        return self.db.scalar(statement)

    def update_status(
        self,
        document_id: UUID,
        status: DocumentStatus,
    ) -> bool:
        """Update a document's processing status."""
        document = self.get_by_id(document_id)

        if document is None:
            return False

        document.status = status
        self.db.flush()

        return True
