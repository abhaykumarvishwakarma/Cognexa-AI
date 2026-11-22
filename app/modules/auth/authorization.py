from collections.abc import Callable

from fastapi import Depends, HTTPException, status

from app.db.models.user import User
from app.modules.auth.dependencies import get_current_user


def require_roles(*allowed_roles: str) -> Callable[..., User]:
    """Allow access only to users with one of the specified roles."""

    def role_checker(
        current_user: User = Depends(get_current_user),
    ) -> User:
        user_roles = {user_role.role.name for user_role in current_user.roles}

        if not user_roles.intersection(allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )

        return current_user

    return role_checker
