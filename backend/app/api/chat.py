"""HTTP routes for health, model discovery, and streaming chat."""

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.agent import run_chat
from app.auth import require_user
from app.api.files import Bucket
from app.drive import AccountDrive, get_drive
from app.gmail import GmailService, get_gmail
from app.mcp_store import McpStore, get_mcp_store
from app.providers import ChatProvider, ProviderError
from app.schemas import ChatRequest, Connection, ModelInfo

router = APIRouter(prefix="/api", tags=["chat"])


def get_provider(request: Request) -> ChatProvider:
    return request.app.state.provider


Provider = Annotated[ChatProvider, Depends(get_provider)]
Gmail = Annotated[GmailService, Depends(get_gmail)]
Drive = Annotated[AccountDrive, Depends(get_drive)]
Mcp = Annotated[McpStore, Depends(get_mcp_store)]


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.post("/models", dependencies=[Depends(require_user)])
async def models(connection: Connection, provider: Provider) -> list[ModelInfo]:
    try:
        return await provider.models(connection.endpoint)
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/chat", response_class=StreamingResponse, dependencies=[Depends(require_user)])
async def chat(payload: ChatRequest, provider: Provider, bucket: Bucket, gmail: Gmail, drive: Drive, mcp: Mcp):
    async def stream():
        async for event in run_chat(payload, provider, bucket, gmail, drive, mcp):
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(
        stream(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
