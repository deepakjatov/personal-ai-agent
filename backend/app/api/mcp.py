"""HTTP routes for managing per-user, per-workspace Streamable HTTP MCP servers."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from app.mcp_client import McpError
from app.mcp_store import McpStore, get_mcp_store

router = APIRouter(prefix="/api/mcp", tags=["mcp"])
Store = Annotated[McpStore, Depends(get_mcp_store)]


class AddMcpServer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=60)
    url: str = Field(min_length=8, max_length=500)
    token: str | None = Field(default=None, max_length=4096)


class UpdateMcpServer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool | None = None
    enabled_tools: list[str] | None = Field(default=None, max_length=100)
    token: str | None = Field(default=None, max_length=4096)
    clear_token: bool = False


@router.get("/servers")
def list_servers(store: Store):
    return {"servers": store.list_servers()}


@router.post("/servers", status_code=201)
async def add_server(payload: AddMcpServer, store: Store):
    try:
        return await store.add(payload.name, payload.url, payload.token)
    except McpError as exc:
        raise HTTPException(exc.status, exc.detail) from exc


@router.patch("/servers/{server_id}")
def update_server(server_id: UUID, payload: UpdateMcpServer, store: Store):
    try:
        return store.update(
            server_id,
            enabled=payload.enabled,
            enabled_tools=payload.enabled_tools,
            token=payload.token,
            clear_token=payload.clear_token,
        )
    except McpError as exc:
        raise HTTPException(exc.status, exc.detail) from exc


@router.post("/servers/{server_id}/refresh")
async def refresh_server(server_id: UUID, store: Store):
    try:
        return await store.refresh(server_id)
    except McpError as exc:
        raise HTTPException(exc.status, exc.detail) from exc


@router.delete("/servers/{server_id}", status_code=204)
def remove_server(server_id: UUID, store: Store):
    try:
        store.remove(server_id)
    except McpError as exc:
        raise HTTPException(exc.status, exc.detail) from exc
    return Response(status_code=204)
