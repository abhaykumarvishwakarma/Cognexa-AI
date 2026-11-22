from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete

from app.core.security import create_access_token
from app.db.models.user import User
from app.db.repositories.user_repository import UserRepository
from app.db.session import SessionLocal
from app.main import app
from app.modules.auth.schemas import UserRegisterRequest
from app.modules.auth.service import AuthService


def test_admin_endpoint_enforces_role_permissions() -> None:
    admin_email = f"{uuid4().hex}@example.com"
    employee_email = f"{uuid4().hex}@example.com"
    password = SecretStr("SecurePassword@123")

    try:
        with SessionLocal() as db:
            service = AuthService(db)

            admin_user = service.register_user(
                UserRegisterRequest(
                    email=admin_email,
                    full_name="Test Admin",
                    password=password,
                )
            )

            employee_user = service.register_user(
                UserRegisterRequest(
                    email=employee_email,
                    full_name="Test Employee",
                    password=password,
                )
            )

            repository = UserRepository(db)
            admin_role = repository.get_role_by_name("admin")

            assert admin_role is not None

            repository.assign_role(admin_user, admin_role)
            db.commit()

            admin_token = create_access_token(admin_user.id)
            employee_token = create_access_token(employee_user.id)

        with TestClient(app) as client:
            admin_response = client.get(
                "/api/v1/admin/users",
                headers={"Authorization": f"Bearer {admin_token}"},
            )

            assert admin_response.status_code == 200

            returned_emails = {user["email"] for user in admin_response.json()}

            assert admin_email in returned_emails
            assert employee_email in returned_emails

            employee_response = client.get(
                "/api/v1/admin/users",
                headers={"Authorization": f"Bearer {employee_token}"},
            )

            assert employee_response.status_code == 403

            anonymous_response = client.get(
                "/api/v1/admin/users",
            )

            assert anonymous_response.status_code == 401

    finally:
        with SessionLocal() as db:
            db.execute(delete(User).where(User.email.in_([admin_email, employee_email])))
            db.commit()
