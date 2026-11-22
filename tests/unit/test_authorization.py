from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.db.models.role import Role
from app.db.models.user import User
from app.db.models.user_role import UserRole
from app.modules.auth.authorization import require_roles


def create_user_with_roles(*role_names: str) -> User:
    """Create a mock user with assigned roles."""

    user = MagicMock(spec=User)
    user.roles = []

    for role_name in role_names:
        role = MagicMock(spec=Role)
        role.name = role_name

        user_role = MagicMock(spec=UserRole)
        user_role.role = role

        user.roles.append(user_role)

    return user


def test_admin_can_access_admin_resource() -> None:
    user = create_user_with_roles("admin")
    role_checker = require_roles("admin")

    result = role_checker(current_user=user)

    assert result is user


def test_employee_cannot_access_admin_resource() -> None:
    user = create_user_with_roles("employee")
    role_checker = require_roles("admin")

    with pytest.raises(HTTPException) as exc_info:
        role_checker(current_user=user)

    assert exc_info.value.status_code == 403


def test_document_manager_can_access_allowed_resource() -> None:
    user = create_user_with_roles("document_manager")
    role_checker = require_roles("admin", "document_manager")

    result = role_checker(current_user=user)

    assert result is user


def test_user_without_roles_is_forbidden() -> None:
    user = create_user_with_roles()
    role_checker = require_roles("admin")

    with pytest.raises(HTTPException) as exc_info:
        role_checker(current_user=user)

    assert exc_info.value.status_code == 403


def test_user_with_multiple_roles_can_access_resource() -> None:
    user = create_user_with_roles("employee", "document_manager")
    role_checker = require_roles("document_manager")

    result = role_checker(current_user=user)

    assert result is user
