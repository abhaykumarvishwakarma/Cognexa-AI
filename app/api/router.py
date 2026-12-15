from fastapi import APIRouter

from app.api.v1 import (
    admin,
    auth,
    conversations,
    documents,
    feedback,
    generation,
    health,
)
from app.core.config import settings

api_router = APIRouter()

api_router.include_router(admin.router)
api_router.include_router(auth.router)
api_router.include_router(health.router)
api_router.include_router(documents.router)
api_router.include_router(generation.router)
api_router.include_router(conversations.router)
api_router.include_router(feedback.router)

root_router = APIRouter()

root_router.include_router(
    api_router,
    prefix=settings.API_V1_PREFIX,
)
