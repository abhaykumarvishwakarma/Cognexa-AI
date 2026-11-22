from collections.abc import Generator
from uuid import uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.db.models.user import User
from app.db.session import SessionLocal
from app.modules.auth.schemas import UserLoginRequest, UserRegisterRequest
from app.modules.auth.service import AuthService, InvalidCredentialsError


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def test_login_user_successfully(db: Session) -> None:
    email = f"{uuid4().hex}@example.com"
    password = "SecurePassword@123"

    try:
        service = AuthService(db)

        service.register_user(
            UserRegisterRequest(
                email=email,
                full_name="Test User",
                password=SecretStr(password),
            )
        )

        user = service.login_user(
            UserLoginRequest(
                email=email,
                password=SecretStr(password),
            )
        )

        assert user.email == email
        assert user.last_login_at is not None
        assert verify_password(password, user.hashed_password)

    finally:
        db.query(User).filter(User.email == email).delete()
        db.commit()


def test_login_rejects_incorrect_password(db: Session) -> None:
    email = f"{uuid4().hex}@example.com"

    try:
        service = AuthService(db)

        service.register_user(
            UserRegisterRequest(
                email=email,
                full_name="Test User",
                password=SecretStr("SecurePassword@123"),
            )
        )

        with pytest.raises(InvalidCredentialsError):
            service.login_user(
                UserLoginRequest(
                    email=email,
                    password=SecretStr("WrongPassword@123"),
                )
            )

    finally:
        db.query(User).filter(User.email == email).delete()
        db.commit()


def test_login_rejects_unknown_email(db: Session) -> None:
    service = AuthService(db)

    with pytest.raises(InvalidCredentialsError):
        service.login_user(
            UserLoginRequest(
                email=f"{uuid4().hex}@example.com",
                password=SecretStr("SecurePassword@123"),
            )
        )
