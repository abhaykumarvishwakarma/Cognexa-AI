from uuid import uuid4

import pytest
from pydantic import SecretStr, ValidationError

from app.modules.auth.schemas import (
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)


def test_valid_registration_request() -> None:
    request = UserRegisterRequest(
        email="employee@example.com",
        full_name="John Doe",
        password=SecretStr("SecurePassword@123"),
    )

    assert request.email == "employee@example.com"
    assert request.full_name == "John Doe"


def test_registration_rejects_invalid_email() -> None:
    with pytest.raises(ValidationError):
        UserRegisterRequest(
            email="invalid-email",
            full_name="John Doe",
            password=SecretStr("SecurePassword@123"),
        )


def test_registration_rejects_short_password() -> None:
    with pytest.raises(ValidationError):
        UserRegisterRequest(
            email="employee@example.com",
            full_name="John Doe",
            password=SecretStr("short"),
        )


def test_login_request_accepts_valid_credentials() -> None:
    request = UserLoginRequest(
        email="employee@example.com",
        password=SecretStr("SecurePassword@123"),
    )

    assert request.email == "employee@example.com"


def test_user_response_excludes_password_hash() -> None:
    response = UserResponse(
        id=uuid4(),
        email="employee@example.com",
        full_name="John Doe",
        is_active=True,
        is_verified=False,
    )

    assert "hashed_password" not in response.model_dump()
