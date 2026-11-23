import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.exceptions import (
    ApplicationException,
    register_exception_handlers,
)
from app.core.logging import get_logger

logger = get_logger(__name__)

# Create an isolated application for testing
exception_test_app = FastAPI()

register_exception_handlers(exception_test_app)


@exception_test_app.get("/test-error")
async def raise_application_error() -> None:
    raise ApplicationException(
        message="Test resource not found",
        status_code=404,
        error_code="RESOURCE_NOT_FOUND",
    )


@pytest.mark.anyio
async def test_application_exception_handler() -> None:
    transport = ASGITransport(
        app=exception_test_app,
        raise_app_exceptions=False,
    )

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get("/test-error")

    assert response.status_code == 404

    data = response.json()

    assert not data["success"]

    assert data["error"]["code"] == "RESOURCE_NOT_FOUND"
    assert data["error"]["message"] == "Test resource not found"
