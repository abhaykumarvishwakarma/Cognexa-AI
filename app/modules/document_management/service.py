import hashlib
import logging
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models.document import (
    Document,
    DocumentPermission,
    DocumentPermissionLevel,
)
from app.db.models.user import User
from app.db.repositories.document_repository import DocumentRepository
from app.db.repositories.outbox_repository import OutboxEventRepository
from app.db.repositories.user_repository import UserRepository
from app.integrations.storage.s3 import S3Storage
from app.modules.document_management.authorization import (
    DocumentAccessDeniedError,
    DocumentAuthorizationService,
    DocumentNotFoundError,
)

logger = logging.getLogger(__name__)


class DocumentAlreadyExistsError(Exception):
    """Raised when a document with the same storage key already exists."""


class DocumentService:
    """Business logic for document management."""

    def __init__(
        self,
        db: Session,
        storage: S3Storage | None = None,
    ) -> None:
        self.db = db
        self.repository = DocumentRepository(db)
        self.outbox_repository = OutboxEventRepository(db)
        self.authorization = DocumentAuthorizationService(self.repository)
        self.storage = storage if storage is not None else S3Storage()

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
            self.db.flush()

            self.repository.grant_permission(
                document_id=document.id,
                user_id=uploaded_by.id,
                permission=DocumentPermissionLevel.MANAGE,
                granted_by=uploaded_by.id,
            )

            self.outbox_repository.create(
                event_type="document.ingestion_requested",
                aggregate_id=document.id,
                payload={
                    "document_id": str(document.id),
                },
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

    def upload_document(
        self,
        *,
        file_content: bytes,
        original_filename: str,
        content_type: str,
        uploaded_by: User,
        title: str | None = None,
        description: str | None = None,
    ) -> Document:
        if not file_content:
            raise ValueError("File content cannot be empty.")

        checksum = hashlib.sha256(file_content).hexdigest()
        storage_key = f"documents/{uuid4().hex}"

        self.storage.upload_file(
            file_content=file_content,
            storage_key=storage_key,
            content_type=content_type,
        )

        try:
            return self.create_document(
                original_filename=original_filename,
                storage_key=storage_key,
                content_type=content_type,
                file_size=len(file_content),
                checksum=checksum,
                uploaded_by=uploaded_by,
                title=title,
                description=description,
            )
        except Exception:
            try:
                self.storage.delete_object(storage_key)
            except Exception:
                logger.exception(
                    "Failed to clean up uploaded S3 object. storage_key=%s",
                    storage_key,
                )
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
    ) -> tuple[list[Document], int]:
        """List accessible documents with the total count."""
        if self.authorization.is_admin(current_user):
            documents = self.repository.list_all(
                limit=limit,
                offset=offset,
            )
            total = self.repository.count_all()
        else:
            documents = self.repository.list_accessible(
                user_id=current_user.id,
                limit=limit,
                offset=offset,
            )
            total = self.repository.count_accessible(
                user_id=current_user.id,
            )

        return documents, total

    def grant_access(
        self,
        *,
        document_id: UUID,
        target_user_id: UUID,
        permission: DocumentPermissionLevel,
        granted_by: User,
    ) -> DocumentPermission:
        """Grant or update a user's document permission."""

        document = self.authorization.require_manage(
            granted_by,
            document_id,
        )

        if target_user_id == granted_by.id:
            raise ValueError("You cannot grant document permission to yourself.")

        target_user = UserRepository(self.db).get_by_id(target_user_id)

        if target_user is None or not target_user.is_active:
            raise DocumentNotFoundError("Target user not found or inactive.")

        target_roles = {user_role.role.name for user_role in target_user.roles}

        is_target_document_manager = "document_manager" in target_roles

        if permission == DocumentPermissionLevel.MANAGE and not is_target_document_manager:
            raise DocumentAccessDeniedError(
                "MANAGE permission can only be granted to document managers."
            )

        try:
            permission_record = self.repository.grant_permission(
                document_id=document.id,
                user_id=target_user.id,
                permission=permission,
                granted_by=granted_by.id,
            )

            self.db.commit()
            self.db.refresh(permission_record)

            return permission_record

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
