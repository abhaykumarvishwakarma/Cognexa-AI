
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.security import hash_password
from app.db.models.user import User
from app.db.session import SessionLocal
from app.main import app


def test_change_password_complete_flow() -> None:
    email = f"{uuid4().hex}@example.com"
    old_password = "OldSecurePassword@123"
    new_password = "NewSecurePassword@456"

    user_id = None

    try:
        # Create a test user directly because public registration is disabled.
        with SessionLocal() as db:
            user = User(
                email=email,
                full_name="Password Test User",
                hashed_password=hash_password(old_password),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            user_id = user.id

        with TestClient(app) as client:
            # 1. Reject unauthenticated password change.
            unauthenticated_response = client.post(
                "/api/v1/auth/change-password",
                json={
                    "current_password": old_password,
                    "new_password": new_password,
                },
            )
            assert unauthenticated_response.status_code == 401

            # 2. Login with the original password.
            login_response = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": old_password},
            )

            print("LOGIN STATUS:", login_response.status_code)
            print("LOGIN RESPONSE:", login_response.text)

            assert login_response.status_code == 200

            token = login_response.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # 3. Reject incorrect current password.
            wrong_password_response = client.post(
                "/api/v1/auth/change-password",
                headers=headers,
                json={
                    "current_password": "WrongCurrentPassword@123",
                    "new_password": new_password,
                },
            )
            assert wrong_password_response.status_code == 400

            # 4. Reject reusing the current password.
            same_password_response = client.post(
                "/api/v1/auth/change-password",
                headers=headers,
                json={
                    "current_password": old_password,
                    "new_password": old_password,
                },
            )
            assert same_password_response.status_code == 400

            # 5. Reject a password shorter than 12 characters.
            weak_password_response = client.post(
                "/api/v1/auth/change-password",
                headers=headers,
                json={
                    "current_password": old_password,
                    "new_password": "Short123",
                },
            )
            assert weak_password_response.status_code == 422

            # 6. Successfully change the password.
            change_response = client.post(
                "/api/v1/auth/change-password",
                headers=headers,
                json={
                    "current_password": old_password,
                    "new_password": new_password,
                },
            )
            assert change_response.status_code == 204

            # 7. Old password must no longer work.
            old_login_response = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": old_password},
            )
            assert old_login_response.status_code == 401

            # 8. New password must work.
            new_login_response = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": new_password},
            )
            assert new_login_response.status_code == 200
            assert new_login_response.json()["access_token"]

    finally:
        # Clean up only the user created by this test.
        if user_id is not None:
            with SessionLocal() as db:
                db.execute(delete(User).where(User.id == user_id))
                db.commit()
