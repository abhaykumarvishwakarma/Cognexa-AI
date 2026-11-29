from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest

from app.db.models.document import (
    Document,
    DocumentPermission,
    DocumentPermissionLevel,
)
from app.db.models.role import Role
from app.db.models.user import User
from app.db.models.user_role import UserRole
from app.db.repositories.document_repository import DocumentRepository
from app.modules.document_management.authorization import (
    DocumentAccessDeniedError,
    DocumentAuthorizationService,
    DocumentNotFoundError,
)


def create_user(user_id: UUID | None = None, *role_names: str) -> User:
    """Create a mock user with assigned roles."""
    user = MagicMock(spec=User)
    user.id = user_id or uuid4()
    user.roles = []

    for role_name in role_names:
        role = MagicMock(spec=Role)
        role.name = role_name

        user_role = MagicMock(spec=UserRole)
        user_role.role = role

        user.roles.append(user_role)

    return user


def create_document(uploaded_by: UUID | None = None) -> Document:
    """Create a mock document."""
    document = MagicMock(spec=Document)
    document.id = uuid4()
    document.uploaded_by = uploaded_by or uuid4()
    document.deletion_requested_at = None
    return document


def create_service(
    permission: DocumentPermission | None = None,
    document: Document | None = None,
) -> tuple[DocumentAuthorizationService, MagicMock]:
    """Create the authorization service with a mocked repository."""
    repository = MagicMock(spec=DocumentRepository)
    repository.get_by_id.return_value = document
    repository.get_permission.return_value = permission

    service = DocumentAuthorizationService(repository)
    return service, repository


def test_admin_can_read_and_manage_any_document() -> None:
    user = create_user(None, "admin")
    document = create_document()

    service, _ = create_service(document=document)

    assert service.can_read(user, document) is True
    assert service.can_manage(user, document) is True


def test_document_manager_with_manage_permission_can_read_and_manage() -> None:
    user = create_user(None, "document_manager")
    document = create_document()

    permission = MagicMock(spec=DocumentPermission)
    permission.permission = DocumentPermissionLevel.MANAGE

    service, _ = create_service(
        permission=permission,
        document=document,
    )

    assert service.can_read(user, document) is True
    assert service.can_manage(user, document) is True


def test_read_permission_allows_read_but_not_manage() -> None:
    user = create_user(None, "employee")
    document = create_document()

    permission = MagicMock(spec=DocumentPermission)
    permission.permission = DocumentPermissionLevel.READ

    service, repository = create_service(
        permission=permission,
        document=document,
    )

    assert service.can_read(user, document) is True
    assert service.can_manage(user, document) is False

    repository.get_permission.assert_called_with(document.id, user.id)


def test_manage_permission_allows_read_and_manage() -> None:
    user = create_user(None, "document_manager")
    document = create_document()

    permission = MagicMock(spec=DocumentPermission)
    permission.permission = DocumentPermissionLevel.MANAGE

    service, _ = create_service(
        permission=permission,
        document=document,
    )

    assert service.can_read(user, document) is True
    assert service.can_manage(user, document) is True


def test_user_without_permission_cannot_read_or_manage() -> None:
    user = create_user(None, "employee")
    document = create_document()

    service, _ = create_service(document=document)

    assert service.can_read(user, document) is False
    assert service.can_manage(user, document) is False


def test_employee_cannot_manage_even_with_manage_permission() -> None:
    employee = create_user(None, "employee")
    document = create_document()

    permission = MagicMock(spec=DocumentPermission)
    permission.permission = DocumentPermissionLevel.MANAGE

    service, _ = create_service(
        permission=permission,
        document=document,
    )

    assert service.can_read(employee, document) is True
    assert service.can_manage(employee, document) is False


def test_document_manager_without_permission_cannot_access_document() -> None:
    hr = create_user(None, "document_manager")
    document = create_document()

    service, _ = create_service(document=document)

    assert service.can_read(hr, document) is False
    assert service.can_manage(hr, document) is False


def test_require_read_rejects_unauthorized_user() -> None:
    user = create_user(None, "employee")
    document = create_document()

    service, _ = create_service(document=document)

    with pytest.raises(DocumentAccessDeniedError):
        service.require_read(user, document.id)


def test_require_manage_rejects_read_only_user() -> None:
    user = create_user(None, "document_manager")
    document = create_document()

    permission = MagicMock(spec=DocumentPermission)
    permission.permission = DocumentPermissionLevel.READ

    service, _ = create_service(
        permission=permission,
        document=document,
    )

    with pytest.raises(DocumentAccessDeniedError):
        service.require_manage(user, document.id)


def test_missing_document_raises_not_found_error() -> None:
    user = create_user(None, "employee")

    service, _ = create_service(document=None)

    with pytest.raises(DocumentNotFoundError):
        service.require_read(user, uuid4())


def test_user_cannot_read_document_pending_deletion() -> None:
    user = create_user(None, "employee")
    document = create_document()
    document.deletion_requested_at = MagicMock()

    service, _ = create_service(document=document)

    assert service.can_read(user, document) is False


def test_admin_cannot_manage_document_pending_deletion() -> None:
    user = create_user(None, "admin")
    document = create_document()
    document.deletion_requested_at = MagicMock()

    service, _ = create_service(document=document)

    assert service.can_manage(user, document) is False
