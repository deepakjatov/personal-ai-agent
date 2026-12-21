"""HTTP routes for managing encrypted per-workspace cloud LLM provider API keys."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from app.provider_keys import CLOUD_PROVIDERS, ProviderKeyStore, get_provider_keys

router = APIRouter(prefix="/api/providers", tags=["providers"])
KeyStore = Annotated[ProviderKeyStore, Depends(get_provider_keys)]


class SaveKeyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api_key: str = Field(min_length=1, max_length=512)


@router.get("")
async def list_providers(store: KeyStore):
    return {"providers": await run_in_threadpool(store.status)}


@router.put("/{provider}")
async def save_provider_key(provider: str, payload: SaveKeyPayload, store: KeyStore):
    if provider not in CLOUD_PROVIDERS:
        raise HTTPException(404, "Unsupported provider.")
    return await run_in_threadpool(store.save, provider, payload.api_key)  # type: ignore[arg-type]


@router.delete("/{provider}")
async def delete_provider_key(provider: str, store: KeyStore):
    if provider not in CLOUD_PROVIDERS:
        raise HTTPException(404, "Unsupported provider.")
    return await run_in_threadpool(store.delete, provider)  # type: ignore[arg-type]
