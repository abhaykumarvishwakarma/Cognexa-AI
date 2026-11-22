from uuid import uuid4
from sqlalchemy import delete

from app.db.models.user import User
from app.db.session import SessionLocal

from fastapi.testclient import TestClient

from app.main import app


def test_complete_authentication_flow() -> None:
    email = f"{uuid4().hex}@example.com"
    password = "SecurePassword@123"
  
    try:
        with TestClient(app) as client:
            # 1. Register
            register_response = client.post(
                "/api/v1/auth/register",
                json={
                    "email": email,
                    "full_name": "API Test User",
                    "password": password,
                },
            )

            assert register_response.status_code == 201
            assert register_response.json()["email"] == email

            # 2. Login
            login_response = client.post(
                "/api/v1/auth/login",
                json={
                    "email": email,
                    "password": password,
                },
            )

            assert login_response.status_code == 200

            token = login_response.json()["access_token"]
            assert token

            # 3. Access protected endpoint
            me_response = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )

            assert me_response.status_code == 200
            assert me_response.json()["email"] == email

            # 4. Reject request without token
            unauthorized_response = client.get("/api/v1/auth/me")

            assert unauthorized_response.status_code == 401

            # 5. Reject invalid token
            invalid_response = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": "Bearer invalid.token.value"},
            )

            assert invalid_response.status_code == 401

    finally:
        # Clean up: Delete the test user from the database
        with SessionLocal() as db:
            db.execute(delete(User).where(User.email == email))
            db.commit()