from uuid import uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.db.models.user import User
from app.db.models.user_role import UserRole
from app.db.repositories.user_repository import UserRepository
from app.db.session import SessionLocal
from app.modules.auth.schemas import UserRegisterRequest
from app.modules.auth.service import (
    AuthService,
    EmailAlreadyRegisteredError,
)


@pytest.fixture
def db() -> Session:  # type: ignore
    session = SessionLocal()

    try:
        yield session
    finally:
        session.close()


def test_register_user_successfully(db: Session) -> None:
    email = f"test-{uuid4().hex}@example.com"
    password = "Cognexa@Secure123"

    try:
        request = UserRegisterRequest(
            email=email,
            full_name="Test Employee",
            password=SecretStr(password),
        )

        service = AuthService(db)
        user = service.register_user(request)

        assert user.email == email
        assert user.full_name == "Test Employee"
        assert user.hashed_password != password
        assert verify_password(password, user.hashed_password)

        role_assignment = db.scalar(select(UserRole).where(UserRole.user_id == user.id))

        assert role_assignment is not None

        role = UserRepository(db).get_role_by_name("employee")

        assert role is not None
        assert role_assignment.role_id == role.id

    finally:
        db.execute(delete(User).where(User.email == email))
        db.commit()


def test_register_user_rejects_duplicate_email(db: Session) -> None:
    email = f"duplicate-{uuid4().hex}@example.com"

    request = UserRegisterRequest(
        email=email,
        full_name="Test Employee",
        password=SecretStr("Cognexa@Secure123"),
    )

    try:
        service = AuthService(db)

        service.register_user(request)

        with pytest.raises(EmailAlreadyRegisteredError):
            service.register_user(request)

    finally:
        db.execute(delete(User).where(User.email == email))
        db.commit()


def test_register_user_rolls_back_on_role_assignment_failure(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    email = f"rollback-{uuid4().hex}@example.com"

    request = UserRegisterRequest(
        email=email,
        full_name="Rollback Employee",
        password=SecretStr("Cognexa@Secure123"),
    )

    def fail_role_assignment(
        self: UserRepository,
        user: User,
        role: object,
    ) -> None:
        raise RuntimeError("Simulated role assignment failure")

    monkeypatch.setattr(
        UserRepository,
        "assign_role",
        fail_role_assignment,
    )

    try:
        service = AuthService(db)

        with pytest.raises(
            RuntimeError,
            match="Simulated role assignment failure",
        ):
            service.register_user(request)

        user = db.scalar(select(User).where(User.email == email))

        assert user is None

    finally:
        db.execute(delete(User).where(User.email == email))
        db.commit()
