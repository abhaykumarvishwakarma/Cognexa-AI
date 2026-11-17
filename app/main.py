from fastapi import FastAPI

from app.api.router import root_router
from app.core.config import settings

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Cognexa AI API",
)

app.include_router(root_router)


@app.get("/", summary="Root Endpoint")
async def root() -> dict[str, str]:
    return {
        "message": "Welcome to Cognexa AI",
        "version": settings.APP_VERSION,
    }