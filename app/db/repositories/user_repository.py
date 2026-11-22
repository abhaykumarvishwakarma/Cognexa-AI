import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.role import Role
from app.db.models.user import User
from app.db.models.user_role import UserRole


class UserRepository:
    """Repository for user and role database operations."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_user(
        self,
        email: str,
        full_name: str,
        hashed_password: str,
    ) -> User:
        """Create a new user."""

        user = User(
            email=email,
            full_name=full_name,
            hashed_password=hashed_password,
        )

        self.db.add(user)
        self.db.flush()

        return user

    def get_by_email(self, email: str) -> User | None:
        """Retrieve a user by email."""

        statement = select(User).where(User.email == email)

        return self.db.scalar(statement)

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        """Retrieve a user by UUID."""

        statement = select(User).where(User.id == user_id)

        return self.db.scalar(statement)

    def get_role_by_name(self, role_name: str) -> Role | None:
        """Retrieve a role by its name."""

        statement = select(Role).where(Role.name == role_name)

        return self.db.scalar(statement)

    def assign_role(self, user: User, role: Role) -> None:
        """Assign a role to a user."""

        existing_assignment = self.db.get(
            UserRole,
            (user.id, role.id),
        )

        if existing_assignment is not None:
            return

        assignment = UserRole(
            user_id=user.id,
            role_id=role.id,
        )

        self.db.add(assignment)
        self.db.flush()

    def list_users(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> list[User]:
        """Retrieve users with pagination."""

        statement = select(User).order_by(User.email).offset(offset).limit(limit)

        return list(self.db.scalars(statement).all())
