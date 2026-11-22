from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models.user import User
from app.db.repositories.user_repository import UserRepository
from app.modules.auth.schemas import UserRegisterRequest


class EmailAlreadyRegisteredError(Exception):
    """Raised when an email address is already registered."""


class DefaultRoleNotConfiguredError(Exception):
    """Raised when the default employee role is missing."""


def _is_email_unique_violation(error: IntegrityError) -> bool:
    """Check whether an integrity error is a duplicate email violation."""

    original_error = error.orig
    sqlstate = getattr(original_error, "sqlstate", None)
    diagnostic = getattr(original_error, "diag", None)
    constraint_name = getattr(diagnostic, "constraint_name", None)

    return sqlstate == "23505" and constraint_name == "ix_users_email"


class AuthService:
    """Business logic for authentication operations."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.user_repository = UserRepository(db)

    def register_user(self, request: UserRegisterRequest) -> User:
        """Register a user and assign the default employee role."""

        try:
            existing_user = self.user_repository.get_by_email(str(request.email))

            if existing_user is not None:
                raise EmailAlreadyRegisteredError("An account with this email already exists.")

            employee_role = self.user_repository.get_role_by_name("employee")

            if employee_role is None:
                raise DefaultRoleNotConfiguredError(
                    "The default employee role has not been configured."
                )

            user = self.user_repository.create_user(
                email=str(request.email),
                full_name=request.full_name,
                hashed_password=hash_password(request.password.get_secret_value()),
            )

            self.user_repository.assign_role(user, employee_role)

            self.db.commit()
            self.db.refresh(user)

            return user

        except IntegrityError as exc:
            self.db.rollback()

            if _is_email_unique_violation(exc):
                raise EmailAlreadyRegisteredError(
                    "An account with this email already exists."
                ) from exc

            raise

        except Exception:
            self.db.rollback()
            raise
