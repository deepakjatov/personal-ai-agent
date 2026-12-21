"""Aggregated FastAPI routers."""

from fastapi import APIRouter, Depends

from app.auth import require_user
from app.api.accounts import router as account_router
from app.api.google import router as google_router
from app.api.chat import get_provider
from app.api.chat import router as chat_router
from app.api.email import router as email_router
from app.api.drive import router as drive_router
from app.api.mcp import router as mcp_router
from app.api.providers import router as providers_router
from app.api.tools import router as tools_router
from app.api.files import router as files_router
from app.api.notifications import router as notification_router
from app.api.gmail_events import router as gmail_events_router

router = APIRouter()
router.include_router(account_router)
router.include_router(google_router)
router.include_router(notification_router)
router.include_router(gmail_events_router)
router.include_router(chat_router)
router.include_router(files_router, dependencies=[Depends(require_user)])
router.include_router(email_router, dependencies=[Depends(require_user)])
router.include_router(drive_router, dependencies=[Depends(require_user)])
router.include_router(mcp_router, dependencies=[Depends(require_user)])
router.include_router(providers_router, dependencies=[Depends(require_user)])
router.include_router(tools_router, dependencies=[Depends(require_user)])

__all__ = ["get_provider", "router"]
