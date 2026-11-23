from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.db.models.document import (
    Document,
    DocumentPermission,
    DocumentPermissionLevel,
)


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
        """List documents uploaded by or explicitly shared with a user."""
        statement = (
            select(Document)
            .outerjoin(
                DocumentPermission,
                and_(
                    DocumentPermission.document_id == Document.id,
                    DocumentPermission.user_id == user_id,
                ),
            )
            .where(
                or_(
                    Document.uploaded_by == user_id,
                    DocumentPermission.user_id == user_id,
                )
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
            select(Document).order_by(Document.created_at.desc()).limit(limit).offset(offset)
        )
        return list(self.db.scalars(statement).all())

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
