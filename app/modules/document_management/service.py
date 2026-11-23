from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models.document import (
    Document,
    DocumentPermissionLevel,
)
from app.db.models.user import User
from app.db.repositories.document_repository import DocumentRepository
from app.modules.document_management.authorization import (
    DocumentAuthorizationService,
)


class DocumentAlreadyExistsError(Exception):
    """Raised when a document with the same storage key already exists."""


class DocumentService:
    """Business logic for document management."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repository = DocumentRepository(db)
        self.authorization = DocumentAuthorizationService(self.repository)

    def create_document(
        self,
        *,
        original_filename: str,
        storage_key: str,
        content_type: str,
        file_size: int,
        checksum: str,
        uploaded_by: User,
        title: str | None = None,
        description: str | None = None,
    ) -> Document:
        """Create a document and grant its uploader manage permission."""
        try:
            document = Document(
                original_filename=original_filename,
                storage_key=storage_key,
                content_type=content_type,
                file_size=file_size,
                checksum=checksum,
                uploaded_by=uploaded_by.id,
                title=title,
                description=description,
            )

            self.repository.create(document)

            self.repository.grant_permission(
                document_id=document.id,
                user_id=uploaded_by.id,
                permission=DocumentPermissionLevel.MANAGE,
                granted_by=uploaded_by.id,
            )

            self.db.commit()
            self.db.refresh(document)
            return document

        except IntegrityError as exc:
            self.db.rollback()

            if "uq_documents_storage_key" in str(exc.orig):
                raise DocumentAlreadyExistsError(
                    "A document with this storage key already exists."
                ) from exc

            raise

        except SQLAlchemyError:
            self.db.rollback()
            raise

    def get_document(
        self,
        document_id: UUID,
        current_user: User,
    ) -> Document:
        """Retrieve a document after verifying read access."""
        return self.authorization.require_read(current_user, document_id)

    def list_accessible_documents(
        self,
        current_user: User,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Document]:
        """List documents accessible to the current user."""
        if self.authorization.is_admin(current_user):
            return self.repository.list_all(limit=limit, offset=offset)

        return self.repository.list_accessible(
            user_id=current_user.id,
            limit=limit,
            offset=offset,
        )

    def grant_access(
        self,
        *,
        document_id: UUID,
        target_user_id: UUID,
        permission: DocumentPermissionLevel,
        granted_by: User,
    ) -> None:
        """Grant or update access to a document."""
        document = self.authorization.require_manage(granted_by, document_id)

        try:
            self.repository.grant_permission(
                document_id=document.id,
                user_id=target_user_id,
                permission=permission,
                granted_by=granted_by.id,
            )
            self.db.commit()

        except SQLAlchemyError:
            self.db.rollback()
            raise

    def revoke_access(
        self,
        *,
        document_id: UUID,
        target_user_id: UUID,
        revoked_by: User,
    ) -> bool:
        """Revoke a user's explicit document permission."""
        document = self.authorization.require_manage(revoked_by, document_id)

        if document.uploaded_by == target_user_id:
            raise ValueError("The document uploader's access cannot be revoked.")

        try:
            revoked = self.repository.revoke_permission(
                document_id=document.id,
                user_id=target_user_id,
            )
            self.db.commit()
            return revoked

        except SQLAlchemyError:
            self.db.rollback()
            raise

    def delete_document(
        self,
        document_id: UUID,
        current_user: User,
    ) -> None:
        """Request asynchronous deletion after verifying manage access."""
        document = self.authorization.require_manage(current_user, document_id)

        try:
            self.repository.request_deletion(document.id)
            self.db.commit()

        except SQLAlchemyError:
            self.db.rollback()
            raise
