import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_hash_password_does_not_return_plain_password() -> None:
    password = "Cognexa@Secure123"

    hashed_password = hash_password(password)

    assert hashed_password != password
    assert hashed_password.startswith("$argon2id$")


def test_verify_password_with_correct_password() -> None:
    password = "Cognexa@Secure123"

    hashed_password = hash_password(password)

    assert verify_password(password, hashed_password) is True


def test_verify_password_with_incorrect_password() -> None:
    hashed_password = hash_password("Cognexa@Secure123")

    assert verify_password("WrongPassword123", hashed_password) is False


def test_same_password_generates_different_hashes() -> None:
    password = "Cognexa@Secure123"

    first_hash = hash_password(password)
    second_hash = hash_password(password)

    assert first_hash != second_hash
    assert verify_password(password, first_hash)
    assert verify_password(password, second_hash)


def test_create_and_decode_access_token() -> None:
    user_id = uuid.uuid4()

    token = create_access_token(user_id)
    decoded_user_id = decode_access_token(token)

    assert isinstance(token, str)
    assert decoded_user_id == user_id


def test_decode_expired_access_token() -> None:
    user_id = uuid.uuid4()
    now = datetime.now(UTC)

    payload = {
        "sub": str(user_id),
        "iat": now - timedelta(minutes=10),
        "exp": now - timedelta(minutes=5),
        "type": "access",
    }

    token = jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


def test_decode_token_with_invalid_signature() -> None:
    user_id = uuid.uuid4()
    token = create_access_token(user_id)

    invalid_token = jwt.encode(
        {
            "sub": str(user_id),
            "type": "access",
        },
        "incorrect-secret-key-for-testing-32-bytes",
        algorithm=settings.jwt_algorithm,
    )

    assert token != invalid_token

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(invalid_token)


def test_decode_token_with_invalid_type() -> None:
    user_id = uuid.uuid4()
    now = datetime.now(UTC)

    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=30),
        "type": "refresh",
    }

    token = jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(jwt.InvalidTokenError, match="Invalid token type"):
        decode_access_token(token)


def test_decode_token_with_malformed_user_id() -> None:
    now = datetime.now(UTC)

    payload = {
        "sub": "not-a-valid-uuid",
        "iat": now,
        "exp": now + timedelta(minutes=30),
        "type": "access",
    }

    token = jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(ValueError):
        decode_access_token(token)
