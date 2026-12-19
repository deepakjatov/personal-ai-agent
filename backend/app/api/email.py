"""HTTP routes for read-only Gmail OAuth connection and email lookup."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from starlette.concurrency import run_in_threadpool

from app.gmail import EmailDetail, EmailError, EmailStatus, GmailService, get_gmail

router = APIRouter(prefix="/api/email", tags=["email"])
Gmail = Annotated[GmailService, Depends(get_gmail)]


@router.get("/status")
async def status(service: Gmail) -> EmailStatus:
    return await run_in_threadpool(service.status)


@router.post("/connect")
async def connect(service: Gmail) -> EmailStatus:
    try:
        return await run_in_threadpool(service.connect)
    except EmailError as exc:
        raise HTTPException(exc.status, exc.detail) from exc


@router.post("/disconnect")
async def disconnect(service: Gmail) -> EmailStatus:
    return await run_in_threadpool(service.disconnect)


@router.get("/messages")
async def list_messages(
    service: Gmail,
    q: str = Query(default="", max_length=300),
    limit: int = Query(default=8, ge=1, le=20),
):
    try:
        emails, total = await run_in_threadpool(service.search_messages, q, limit)
        return {"emails": emails, "total": total}
    except EmailError as exc:
        raise HTTPException(exc.status, exc.detail) from exc


@router.get("/messages/{message_id}")
async def read_message(message_id: str, service: Gmail) -> EmailDetail:
    try:
        return await run_in_threadpool(service.get_message, message_id)
    except EmailError as exc:
        raise HTTPException(exc.status, exc.detail) from exc
