"""Session-authenticated notification and device management."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError

from app.auth import User, limit
from app.notifications import push
from app.notifications.jobs import Stage
from app.notifications.store import NotificationStore

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


def get_store(request: Request, user: User):
    return NotificationStore(request.app.state.db, request.app.state.config, user)


Store = Annotated[NotificationStore, Depends(get_store)]


class Preferences(BaseModel):
    monitoring: bool
    categories: list[Stage] = Field(max_length=len(Stage))


class Device(BaseModel):
    subscription: push.Subscription
    label: str = Field(default="Browser", min_length=1, max_length=48)


class ReadRequest(BaseModel):
    id: int | None = Field(gt=0, le=2**63 - 1)


@router.get("")
def history(store: Store, applications: bool = False, before: int | None = Query(None, gt=0, le=2**63-1),
            size: int = Query(30, ge=1, le=100)):
    return store.history(applications, before, size)


@router.get("/unread")
def unread(store: Store):
    return {"unread": store.unread()}


@router.post("/read")
def mark_read(payload: ReadRequest, store: Store):
    if not store.read(payload.id) and payload.id is not None:
        raise HTTPException(404, "Alert not found.")
    return unread(store)


@router.get("/settings")
def settings(store: Store):
    return store.settings()


@router.put("/settings")
def update(payload: Preferences, store: Store):
    if not store.configure(payload.monitoring, list(dict.fromkeys(payload.categories))):
        raise HTTPException(409, "Connect Gmail in Integrations first.")
    return store.settings()


@router.post("/devices", status_code=201)
def subscribe(payload: Device, store: Store, user: User):
    limit(store.db, "push-device:" + str(user.user_id), 10)
    if not store.config.notifications.public_key:
        raise HTTPException(503, "Web Push is not configured on this server.")
    try:
        device = store.register(payload.subscription, payload.label)
    except IntegrityError:
        raise HTTPException(409, "This browser is already registered. Disable its previous subscription first.") from None
    if not device:
        raise HTTPException(403, "Session ended. Sign in again.")
    return {"id": device}


@router.delete("/devices/{device_id}")
def unsubscribe(device_id: UUID, store: Store):
    if not store.remove(device_id):
        raise HTTPException(404, "Device not found.")
    return {"ok": True}


@router.post("/test")
def test_push(store: Store, user: User):
    limit(store.db, "push-test:" + str(user.user_id), 5)
    device = store.current_device()
    if not device:
        raise HTTPException(404, "Enable push on this device first.")
    result = push.send(store.config, device.encrypted_subscription)
    if result in (404, 410):
        store.remove(device.id)
        raise HTTPException(410, "Subscription expired. Enable push again.")
    if not 200 <= result < 300:
        raise HTTPException(502, "Push service unavailable. Check the server configuration and try again.")
    return {"ok": True}
