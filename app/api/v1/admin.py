from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.dependencies import get_db
from app.db.models.user import User
from app.db.repositories.user_repository import UserRepository
from app.modules.auth.authorization import require_roles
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
