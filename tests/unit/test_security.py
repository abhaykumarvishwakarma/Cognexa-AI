from app.core.security import hash_password, verify_password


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
