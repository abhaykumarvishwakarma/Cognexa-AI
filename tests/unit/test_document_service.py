from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.db.models.document import (
    Document,
    DocumentPermissionLevel,
)
from app.db.models.user import User
from app.modules.document_management.authorization import (
    DocumentAccessDeniedError,
    DocumentNotFoundError,
)
from app.modules.document_management.service import (
    DocumentAlreadyExistsError,
    DocumentService,
)


def create_user(*roles: str) -> User:
    user = MagicMock(spec=User)
    user.id = uuid4()
    user.is_active = True
    user.roles = []

    for role_name in roles:
        role = MagicMock()
        role.role.name = role_name
        user.roles.append(role)

    return user


def create_document(uploaded_by: UUID | None = None) -> Document:
    return Document(
        id=uuid4(),
        original_filename="policy.pdf",
        storage_key="documents/policy.pdf",
        content_type="application/pdf",
        file_size=1024,
        checksum="a" * 64,
        uploaded_by=uploaded_by or uuid4(),
    )


def test_create_document_grants_uploader_manage_permission() -> None:
    user = create_user("document_manager")

    with patch("app.modules.document_management.service.DocumentRepository") as repository_class:
        repository = repository_class.return_value

        def add_document(document: Document) -> Document:
            if document.id is None:
                document.id = uuid4()
            return document

        repository.create.side_effect = add_document

        db = MagicMock()
        service = DocumentService(db)

        document = service.create_document(
            original_filename="policy.pdf",
            storage_key="documents/policy.pdf",
            content_type="application/pdf",
            file_size=1024,
            checksum="a" * 64,
            uploaded_by=user,
        )

        assert document.uploaded_by == user.id

        repository.grant_permission.assert_called_once_with(
            document_id=document.id,
            user_id=user.id,
            permission=DocumentPermissionLevel.MANAGE,
            granted_by=user.id,
        )

        db.commit.assert_called_once()
        db.refresh.assert_called_once_with(document)


def test_duplicate_storage_key_rolls_back_transaction() -> None:
    user = create_user("document_manager")

    with patch("app.modules.document_management.service.DocumentRepository") as repository_class:
        repository = repository_class.return_value

        repository.create.side_effect = IntegrityError(
            "INSERT",
            {},
            Exception("uq_documents_storage_key"),
        )

        db = MagicMock()
        service = DocumentService(db)

        with pytest.raises(DocumentAlreadyExistsError):
            service.create_document(
                original_filename="policy.pdf",
                storage_key="documents/policy.pdf",
                content_type="application/pdf",
                file_size=1024,
                checksum="a" * 64,
                uploaded_by=user,
            )

        db.rollback.assert_called_once()
        db.commit.assert_not_called()


def test_list_documents_uses_all_documents_for_admin() -> None:
    admin = create_user("admin")
    documents = [create_document()]

    with patch("app.modules.document_management.service.DocumentRepository") as repository_class:
        repository = repository_class.return_value
        repository.list_all.return_value = documents
        repository.count_all.return_value = 1

        service = DocumentService(MagicMock())

        with patch.object(
            service.authorization,
            "is_admin",
            return_value=True,
        ):
            result, total = service.list_accessible_documents(admin)

        assert result == documents
        assert total == 1

        repository.list_all.assert_called_once_with(
            limit=50,
            offset=0,
        )
        repository.count_all.assert_called_once()
        repository.list_accessible.assert_not_called()


def test_list_documents_filters_non_admin_access() -> None:
    employee = create_user("employee")
    documents = [create_document(uploaded_by=employee.id)]

    with patch("app.modules.document_management.service.DocumentRepository") as repository_class:
        repository = repository_class.return_value
        repository.list_accessible.return_value = documents
        repository.count_accessible.return_value = 1

        service = DocumentService(MagicMock())

        with patch.object(
            service.authorization,
            "is_admin",
            return_value=False,
        ):
            result, total = service.list_accessible_documents(employee)

        assert result == documents
        assert total == 1

        repository.list_accessible.assert_called_once_with(
            user_id=employee.id,
            limit=50,
            offset=0,
        )
        repository.count_accessible.assert_called_once_with(user_id=employee.id)
        repository.list_all.assert_not_called()


def test_grant_access_commits_transaction() -> None:
    manager = create_user("document_manager")
    target_user = create_user("employee")
    document = create_document()

    with (
        patch("app.modules.document_management.service.DocumentRepository") as repository_class,
        patch("app.modules.document_management.service.UserRepository") as user_repository_class,
    ):
        repository = repository_class.return_value

        user_repository_class.return_value.get_by_id.return_value = target_user

        db = MagicMock()
        service = DocumentService(db)

        with patch.object(
            service.authorization,
            "require_manage",
            return_value=document,
        ):
            service.grant_access(
                document_id=document.id,
                target_user_id=target_user.id,
                permission=DocumentPermissionLevel.READ,
                granted_by=manager,
            )

        repository.grant_permission.assert_called_once()
        db.commit.assert_called_once()


def test_grant_access_rejects_unauthorized_user() -> None:
    employee = create_user("employee")

    with patch("app.modules.document_management.service.DocumentRepository"):
        db = MagicMock()
        service = DocumentService(db)

        with patch.object(
            service.authorization,
            "require_manage",
            side_effect=DocumentAccessDeniedError("Access denied."),
        ):
            with pytest.raises(DocumentAccessDeniedError):
                service.grant_access(
                    document_id=uuid4(),
                    target_user_id=uuid4(),
                    permission=DocumentPermissionLevel.READ,
                    granted_by=employee,
                )

        db.commit.assert_not_called()


def test_grant_access_rejects_manage_permission_for_employee() -> None:
    manager = create_user("document_manager")
    employee = create_user("employee")
    document = create_document()

    with (
        patch("app.modules.document_management.service.DocumentRepository") as repository_class,
        patch("app.modules.document_management.service.UserRepository") as user_repository_class,
    ):
        repository = repository_class.return_value

        user_repository_class.return_value.get_by_id.return_value = employee

        db = MagicMock()
        service = DocumentService(db)

        with patch.object(
            service.authorization,
            "require_manage",
            return_value=document,
        ):
            with pytest.raises(
                DocumentAccessDeniedError,
                match="MANAGE permission",
            ):
                service.grant_access(
                    document_id=document.id,
                    target_user_id=employee.id,
                    permission=DocumentPermissionLevel.MANAGE,
                    granted_by=manager,
                )

        repository.grant_permission.assert_not_called()
        db.commit.assert_not_called()


def test_document_manager_can_grant_manage_to_another_manager() -> None:
    manager = create_user("document_manager")
    target_manager = create_user("document_manager")
    document = create_document()

    with (
        patch("app.modules.document_management.service.DocumentRepository") as repository_class,
        patch("app.modules.document_management.service.UserRepository") as user_repository_class,
    ):
        repository = repository_class.return_value

        user_repository_class.return_value.get_by_id.return_value = target_manager

        db = MagicMock()
        service = DocumentService(db)

        with patch.object(
            service.authorization,
            "require_manage",
            return_value=document,
        ):
            service.grant_access(
                document_id=document.id,
                target_user_id=target_manager.id,
                permission=DocumentPermissionLevel.MANAGE,
                granted_by=manager,
            )

        repository.grant_permission.assert_called_once()
        db.commit.assert_called_once()


def test_grant_access_rejects_self_permission() -> None:
    manager = create_user("document_manager")
    document = create_document()

    with patch("app.modules.document_management.service.DocumentRepository") as repository_class:
        repository = repository_class.return_value

        db = MagicMock()
        service = DocumentService(db)

        with patch.object(
            service.authorization,
            "require_manage",
            return_value=document,
        ):
            with pytest.raises(ValueError, match="yourself"):
                service.grant_access(
                    document_id=document.id,
                    target_user_id=manager.id,
                    permission=DocumentPermissionLevel.READ,
                    granted_by=manager,
                )

        repository.grant_permission.assert_not_called()
        db.commit.assert_not_called()


def test_grant_access_rejects_missing_target_user() -> None:
    manager = create_user("document_manager")
    document = create_document()

    with (
        patch("app.modules.document_management.service.DocumentRepository"),
        patch("app.modules.document_management.service.UserRepository") as user_repository_class,
    ):
        user_repository_class.return_value.get_by_id.return_value = None

        db = MagicMock()
        service = DocumentService(db)

        with patch.object(
            service.authorization,
            "require_manage",
            return_value=document,
        ):
            with pytest.raises(DocumentNotFoundError):
                service.grant_access(
                    document_id=document.id,
                    target_user_id=uuid4(),
                    permission=DocumentPermissionLevel.READ,
                    granted_by=manager,
                )

        db.commit.assert_not_called()


def test_uploader_access_cannot_be_revoked() -> None:
    uploader = create_user("document_manager")
    document = create_document(uploaded_by=uploader.id)

    with patch("app.modules.document_management.service.DocumentRepository"):
        db = MagicMock()
        service = DocumentService(db)

        with patch.object(
            service.authorization,
            "require_manage",
            return_value=document,
        ):
            with pytest.raises(ValueError, match="uploader"):
                service.revoke_access(
                    document_id=document.id,
                    target_user_id=uploader.id,
                    revoked_by=uploader,
                )

        db.commit.assert_not_called()


def test_delete_document_requests_deletion() -> None:
    user = create_user("document_manager")
    document = create_document(uploaded_by=user.id)

    with patch("app.modules.document_management.service.DocumentRepository") as repository_class:
        repository = repository_class.return_value

        db = MagicMock()
        service = DocumentService(db)

        with patch.object(
            service.authorization,
            "require_manage",
            return_value=document,
        ):
            service.delete_document(document.id, user)

        repository.request_deletion.assert_called_once_with(document.id)
        db.commit.assert_called_once()
        db.delete.assert_not_called()
