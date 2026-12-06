from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.dependencies import get_db
from app.db.models.user import User
from app.db.repositories.user_repository import UserRepository
from app.modules.auth.dependencies import require_roles
from app.modules.auth.schemas import UserResponse

router = APIRouter(prefix="/admin", tags=["Administration"])


@router.get("/users", response_model=list[UserResponse])
def list_users(
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[UserResponse]:
    """List registered users. Requires administrator access."""

    users = UserRepository(db).list_users(
        limit=limit,
        offset=offset,
    )

    return [UserResponse.model_validate(user) for user in users]


@router.post("/users", response_model=UserResponse)
def admin_create_user(
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
    email: str,
    full_name: str,
    password: str,
    role_name: str = "employee",
) -> UserResponse:
    """Create a new user. Requires administrator access."""

    # Validate that the requested role exists.
    role = UserRepository(db).get_role_by_name(role_name)
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Role '{role_name}' is not configured.",
        )

    # Create the user with a hashed password.
    hashed = hash_password(password)
    user = UserRepository(db).create_user(
        email=email,
        full_name=full_name,
        hashed_password=hashed,
    )

    # Assign the requested role.
    UserRepository(db).assign_role(user, role)

    db.commit()
    db.refresh(user)

    return UserResponse.model_validate(user)
