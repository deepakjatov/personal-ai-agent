"""HTTP route returning live metadata and schemas for all available agent tools."""

from typing import Annotated

from fastapi import APIRouter, Depends
from starlette.concurrency import run_in_threadpool

from app.drive import AccountDrive, get_drive
from app.gmail import GmailService, get_gmail
from app.mcp_store import McpStore, get_mcp_store
from app.tools import TOOLS, ToolContext

router = APIRouter(prefix="/api/tools", tags=["tools"])

Gmail = Annotated[GmailService, Depends(get_gmail)]
Drive = Annotated[AccountDrive, Depends(get_drive)]
Mcp = Annotated[McpStore, Depends(get_mcp_store)]

_BUILTIN_META: dict[str, dict[str, str]] = {
    "find_files": {"source": "storage", "source_label": "Orbit Storage", "access": "read"},
    "find_emails": {"source": "gmail", "source_label": "Gmail", "access": "read"},
    "summarize_emails": {"source": "gmail", "source_label": "Gmail", "access": "read"},
    "draft_email": {"source": "gmail", "source_label": "Gmail", "access": "draft"},
    "find_drive_files": {"source": "drive", "source_label": "Google Drive", "access": "read"},
    "read_drive_file": {"source": "drive", "source_label": "Google Drive", "access": "read"},
}


@router.get("")
async def list_tools(gmail: Gmail, drive: Drive, mcp: Mcp):
    gmail_connected = await run_in_threadpool(gmail.is_connected)
    drive_connected = await run_in_threadpool(drive.is_connected)
    context = ToolContext(bucket=None, gmail=gmail, drive=drive)  # type: ignore[arg-type]

    items: list[dict] = []
    for tool in TOOLS.tools():
        fn = tool.schema.get("function") or {}
        meta = _BUILTIN_META.get(tool.name, {"source": "builtin", "source_label": "Built-in", "access": "read"})
        available = True if tool.available is None else await run_in_threadpool(tool.available, context)
        items.append({
            "name": tool.name,
            "source": meta["source"],
            "source_label": meta["source_label"],
            "access": meta["access"],
            "description": str(fn.get("description") or ""),
            "parameters": fn.get("parameters") or {"type": "object", "properties": {}},
            "available": bool(available),
            "supports_direct": bool(tool.match_direct),
            "kind": "builtin",
        })

    mcp_tools = await run_in_threadpool(mcp.agent_tools)
    for tool in mcp_tools:
        fn = tool.schema.get("function") or {}
        desc = str(fn.get("description") or "")
        server_label = "MCP Server"
        if desc.startswith("[MCP:") and "]" in desc:
            server_label = desc[5:desc.index("]")].strip() or "MCP Server"
            desc = desc[desc.index("]") + 1:].strip()
        items.append({
            "name": tool.name,
            "source": "mcp",
            "source_label": server_label,
            "access": "external",
            "description": desc,
            "parameters": fn.get("parameters") or {"type": "object", "properties": {}},
            "available": True,
            "supports_direct": False,
            "kind": "mcp",
        })

    builtin_count = sum(1 for item in items if item["kind"] == "builtin")
    mcp_count = sum(1 for item in items if item["kind"] == "mcp")
    return {
        "tools": items,
        "summary": {
            "total": len(items),
            "available": sum(1 for item in items if item["available"]),
            "builtin": builtin_count,
            "mcp": mcp_count,
            "gmail_connected": bool(gmail_connected),
            "drive_connected": bool(drive_connected),
        },
    }
