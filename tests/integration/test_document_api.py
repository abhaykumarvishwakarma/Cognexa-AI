from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete

from app.core.security import create_access_token
from app.db.models.document import (
    Document,
    DocumentPermission,
    DocumentPermissionLevel,
)
from app.db.models.user import User
from app.db.repositories.user_repository import UserRepository
from app.db.session import SessionLocal
from app.main import app
from app.modules.auth.schemas import UserRegisterRequest
from app.modules.auth.service import AuthService

PASSWORD = SecretStr("SecurePassword@123")


def create_test_user(*role_names: str) -> UUID:
    email = f"{uuid4().hex}@example.com"

    with SessionLocal() as db:
        user = AuthService(db).register_user(
            UserRegisterRequest(
                email=email,
                full_name="Document API Test",
                password=PASSWORD,
            )
        )

        repository = UserRepository(db)
        for role_name in role_names:
            role = repository.get_role_by_name(role_name)
            assert role is not None
            repository.assign_role(user, role)

        db.commit()
        return user.id


def create_test_document(
    *,
    uploaded_by: UUID,
    read_user_ids: tuple[UUID, ...] = (),
    pending_deletion: bool = False,
) -> UUID:
    with SessionLocal() as db:
        document = Document(
            original_filename="document-api-test.pdf",
            storage_key=f"integration-tests/{uuid4().hex}.pdf",
            content_type="application/pdf",
            file_size=1024,
            checksum="a" * 64,
            uploaded_by=uploaded_by,
            deletion_requested_at=(
                datetime.now(UTC) if pending_deletion else None
            ),
        )
        db.add(document)
        db.flush()
        document_id = document.id

        for user_id in read_user_ids:
            db.add(
                DocumentPermission(
                    document_id=document_id,
                    user_id=user_id,
                    permission=DocumentPermissionLevel.READ,
                    granted_by=uploaded_by,
                )
            )

        db.commit()
        return document_id


def cleanup_test_data(
    *,
    user_ids: list[UUID],
    document_ids: list[UUID],
) -> None:
    with SessionLocal() as db:
        if document_ids:
            db.execute(delete(Document).where(Document.id.in_(document_ids)))
        if user_ids:
            db.execute(delete(User).where(User.id.in_(user_ids)))
        db.commit()


def auth_headers(user_id: UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


def test_admin_retrieves_existing_document() -> None:
    admin_id = create_test_user("admin")
    document_id = create_test_document(uploaded_by=admin_id)

    try:
        with TestClient(app) as client:
            response = client.get(
                f"/api/v1/documents/{document_id}",
                headers=auth_headers(admin_id),
            )

        assert response.status_code == 200
        assert response.json()["id"] == str(document_id)

    finally:
        cleanup_test_data(
            user_ids=[admin_id],
            document_ids=[document_id],
        )


def test_authorized_employee_retrieves_document() -> None:
    admin_id = create_test_user("admin")
    employee_id = create_test_user("employee")
    document_id = create_test_document(
        uploaded_by=admin_id,
        read_user_ids=(employee_id,),
    )

    try:
        with TestClient(app) as client:
            response = client.get(
                f"/api/v1/documents/{document_id}",
                headers=auth_headers(employee_id),
            )

        assert response.status_code == 200
        assert response.json()["id"] == str(document_id)

    finally:
        cleanup_test_data(
            user_ids=[admin_id, employee_id],
            document_ids=[document_id],
        )


def test_unauthorized_employee_receives_403() -> None:
    admin_id = create_test_user("admin")
    employee_id = create_test_user("employee")
    document_id = create_test_document(uploaded_by=admin_id)

    try:
        with TestClient(app) as client:
            response = client.get(
                f"/api/v1/documents/{document_id}",
                headers=auth_headers(employee_id),
            )

        assert response.status_code == 403
        assert response.json()["error"]["message"] == (
            "You do not have permission to access this document."
        )

    finally:
        cleanup_test_data(
            user_ids=[admin_id, employee_id],
            document_ids=[document_id],
        )


def test_nonexistent_document_receives_404() -> None:
    admin_id = create_test_user("admin")
    missing_document_id = uuid4()

    try:
        with TestClient(app) as client:
            response = client.get(
                f"/api/v1/documents/{missing_document_id}",
                headers=auth_headers(admin_id),
            )

        assert response.status_code == 404
        assert response.json()["error"]["message"] == "Document not found."

    finally:
        cleanup_test_data(user_ids=[admin_id], document_ids=[])


def test_document_manager_without_permission_receives_403() -> None:
    admin_id = create_test_user("admin")
    manager_id = create_test_user("document_manager")
    document_id = create_test_document(uploaded_by=admin_id)

    try:
        with TestClient(app) as client:
            response = client.get(
                f"/api/v1/documents/{document_id}",
                headers=auth_headers(manager_id),
            )

        assert response.status_code == 403

    finally:
        cleanup_test_data(
            user_ids=[admin_id, manager_id],
            document_ids=[document_id],
        )


def test_employee_cannot_retrieve_document_outside_access_scope() -> None:
    admin_id = create_test_user("admin")
    employee_id = create_test_user("employee")
    accessible_document_id = create_test_document(
        uploaded_by=admin_id,
        read_user_ids=(employee_id,),
    )
    restricted_document_id = create_test_document(uploaded_by=admin_id)

    try:
        with TestClient(app) as client:
            accessible_response = client.get(
                f"/api/v1/documents/{accessible_document_id}",
                headers=auth_headers(employee_id),
            )
            restricted_response = client.get(
                f"/api/v1/documents/{restricted_document_id}",
                headers=auth_headers(employee_id),
            )

        assert accessible_response.status_code == 200
        assert restricted_response.status_code == 403

    finally:
        cleanup_test_data(
            user_ids=[admin_id, employee_id],
            document_ids=[accessible_document_id, restricted_document_id],
        )


def test_pending_deletion_document_receives_403() -> None:
    admin_id = create_test_user("admin")
    employee_id = create_test_user("employee")
    document_id = create_test_document(
        uploaded_by=admin_id,
        read_user_ids=(employee_id,),
        pending_deletion=True,
    )

    try:
        with TestClient(app) as client:
            employee_response = client.get(
                f"/api/v1/documents/{document_id}",
                headers=auth_headers(employee_id),
            )
            admin_response = client.get(
                f"/api/v1/documents/{document_id}",
                headers=auth_headers(admin_id),
            )

        assert employee_response.status_code == 403
        assert admin_response.status_code == 403

    finally:
        cleanup_test_data(
            user_ids=[admin_id, employee_id],
            document_ids=[document_id],
        )
