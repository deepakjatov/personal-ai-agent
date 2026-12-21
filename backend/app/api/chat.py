"""HTTP routes for health, model discovery, and streaming chat."""

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.agent import run_chat
from app.auth import require_user
from app.api.files import Bucket
from app.drive import AccountDrive, get_drive
from app.gmail import GmailService, get_gmail
from app.mcp_store import McpStore, get_mcp_store
from app.provider_keys import ProviderKeyStore, get_provider_keys
from app.providers import ChatProvider, ProviderError
from app.providers.router import MultiProvider
from app.schemas import ChatRequest, Connection, ModelInfo, ProviderId

router = APIRouter(prefix="/api", tags=["chat"])


def get_provider(request: Request) -> ChatProvider:
    return request.app.state.provider


Provider = Annotated[ChatProvider, Depends(get_provider)]
Gmail = Annotated[GmailService, Depends(get_gmail)]
Drive = Annotated[AccountDrive, Depends(get_drive)]
Mcp = Annotated[McpStore, Depends(get_mcp_store)]


async def bind_provider(request: Request, provider: ChatProvider, target: ProviderId) -> ChatProvider:
    if target == "ollama":
        return provider
    if not isinstance(provider, MultiProvider):
        return provider
    override = request.app.dependency_overrides.get(get_provider_keys)
    if override:
        store: ProviderKeyStore = override()
    else:
        auth_dep = request.app.dependency_overrides.get(require_user, require_user)
        user = auth_dep(request)
        store = ProviderKeyStore(request.app.state.db, request.app.state.config, user)
    api_key = await run_in_threadpool(store.resolve, target)
    return provider.bind(target, api_key)


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.post("/models", dependencies=[Depends(require_user)])
async def models(request: Request, connection: Connection, provider: Provider) -> list[ModelInfo]:
    try:
        bound = await bind_provider(request, provider, connection.provider)
        return await bound.models(connection.endpoint)
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/chat", response_class=StreamingResponse, dependencies=[Depends(require_user)])
async def chat(
    request: Request,
    payload: ChatRequest,
    provider: Provider,
    bucket: Bucket,
    gmail: Gmail,
    drive: Drive,
    mcp: Mcp,
):
    bound = await bind_provider(request, provider, payload.provider)

    async def stream():
        async for event in run_chat(payload, bound, bucket, gmail, drive, mcp):
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(
        stream(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
