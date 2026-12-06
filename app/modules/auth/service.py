from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.rate_limiter import LoginRateLimiter
from app.core.security import hash_password, verify_password
from app.db.models.user import User
from app.db.repositories.user_repository import UserRepository
from app.modules.auth.schemas import UserLoginRequest, UserRegisterRequest


class RateLimitedError(Exception):
    """Raised when login attempt count exceeds the configured rate limit."""


class EmailAlreadyRegisteredError(Exception):
    """Raised when an email address is already registered."""


class DefaultRoleNotConfiguredError(Exception):
    """Raised when the default employee role is missing."""


class InvalidCredentialsError(Exception):
    """Raised when login credentials are invalid."""


class InvalidCurrentPasswordError(Exception):
    """Raised when the current password is incorrect."""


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
        self.rate_limiter = LoginRateLimiter()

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

    def login_user(self, request: UserLoginRequest, client_ip: str | None = None) -> User:
        """Authenticate a user and update their last login timestamp.

        Rate limiting is applied when *client_ip* is provided.  On a successful
        login the attempt counter for that key is reset; failed attempts are
        counted toward the limit.
        """

        email = str(request.email)

        # Rate limiting: check attempt count before attempting authentication.
        # When *client_ip* is None (e.g. tests) the check is skipped.
        if client_ip is not None:
            if self.rate_limiter.is_rate_limited(client_ip, email):
                raise RateLimitedError("Too many login attempts. Please try again later.")

        user = self.user_repository.get_by_email(email)

        if (
            user is None
            or not verify_password(
                request.password.get_secret_value(),
                user.hashed_password,
            )
            or not user.is_active
        ):
            raise InvalidCredentialsError("Invalid email or password.")

        # Successful login – reset the rate‑limit counter for this key.
        if client_ip is not None:
            self.rate_limiter.reset_key(client_ip, email)

        user.last_login_at = datetime.now(UTC)

        try:
            self.db.commit()
            self.db.refresh(user)
        except Exception:
            self.db.rollback()
            raise

        return user

    def change_password(
        self,
        user: User,
        current_password: str,
        new_password: str,
    ) -> None:
        """Change the authenticated user's password."""

        if not verify_password(current_password, user.hashed_password):
            raise InvalidCurrentPasswordError("Current password is incorrect.")

        if verify_password(new_password, user.hashed_password):
            raise ValueError("New password must be different from the current password.")

        user.hashed_password = hash_password(new_password)

        try:
            self.db.commit()
            self.db.refresh(user)
        except Exception:
            self.db.rollback()
            raise
