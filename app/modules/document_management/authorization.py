from uuid import UUID

from app.db.models.document import (
    Document,
    DocumentPermissionLevel,
)
from app.db.models.user import User
from app.db.repositories.document_repository import DocumentRepository


class DocumentNotFoundError(Exception):
    """Raised when a requested document does not exist."""


class DocumentAccessDeniedError(Exception):
    """Raised when a user lacks the required document permission."""


class DocumentAuthorizationService:
    """Enforces document-level access control."""

    def __init__(self, repository: DocumentRepository) -> None:
        self.repository = repository

    def _is_admin(self, user: User) -> bool:
        """Check whether the user has the admin role."""
        return any(user_role.role.name == "admin" for user_role in user.roles)

    def is_admin(self, user: User) -> bool:
        """Public method to check whether the user is an admin."""
        return self._is_admin(user)

    def get_document(self, document_id: UUID) -> Document:
        """Retrieve a document or raise an error if it does not exist."""
        document = self.repository.get_by_id(document_id)

        if document is None:
            raise DocumentNotFoundError("Document not found.")

        return document

    def can_read(self, user: User, document: Document) -> bool:
        """Check whether a user has explicit read access to a document."""
        if document.deletion_requested_at is not None:
            return False

        if self._is_admin(user):
            return True

        permission = self.repository.get_permission(document.id, user.id)

        return permission is not None and permission.permission in (
            DocumentPermissionLevel.READ,
            DocumentPermissionLevel.MANAGE,
        )

    def can_manage(self, user: User, document: Document) -> bool:
        """Check whether an admin or authorized document manager can manage a document."""
        if document.deletion_requested_at is not None:
            return False

        if self._is_admin(user):
            return True

        is_document_manager = any(
            user_role.role.name == "document_manager" for user_role in user.roles
        )

        if not is_document_manager:
            return False

        permission = self.repository.get_permission(document.id, user.id)

        return permission is not None and permission.permission == DocumentPermissionLevel.MANAGE

    def require_read(self, user: User, document_id: UUID) -> Document:
        """Return a document only when the user has read permission."""
        document = self.get_document(document_id)

        if not self.can_read(user, document):
            raise DocumentAccessDeniedError("You do not have permission to access this document.")

        return document

    def require_manage(self, user: User, document_id: UUID) -> Document:
        """Return a document only when the user has manage permission."""
        document = self.get_document(document_id)

        if not self.can_manage(user, document):
            raise DocumentAccessDeniedError("You do not have permission to manage this document.")

        return document
