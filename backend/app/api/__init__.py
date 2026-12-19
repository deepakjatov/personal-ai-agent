"""Aggregated FastAPI routers."""

from fastapi import APIRouter

from app.api.chat import get_provider
from app.api.chat import router as chat_router
from app.api.email import router as email_router
from app.api.files import router as files_router

router = APIRouter()
router.include_router(chat_router)
router.include_router(files_router)
router.include_router(email_router)

__all__ = ["get_provider", "router"]
