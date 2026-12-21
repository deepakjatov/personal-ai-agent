"""Unit tests for GET /api/tools."""

import unittest

import httpx

from app.auth import require_user
from app.drive import get_drive
from app.gmail import get_gmail
from app.main import app
from app.mcp_store import get_mcp_store
from app.tools.base import AgentTool


class _StatusStub:
    def __init__(self, connected: bool):
        self._connected = connected

    def is_connected(self) -> bool:
        return self._connected


class _McpStub:
    def agent_tools(self):
        return [
            AgentTool(
                name="mcp_github_abc123__list_issues",
                schema={
                    "type": "function",
                    "function": {
                        "name": "mcp_github_abc123__list_issues",
                        "description": "[MCP: GitHub] List repository issues",
                        "parameters": {
                            "type": "object",
                            "properties": {"repo": {"type": "string", "description": "Repository slug"}},
                            "required": ["repo"],
                        },
                    },
                },
                enabled=lambda req: req.mcp_tools,
                parse_arguments=lambda raw: raw,
                start_event=lambda args, direct: {"type": "tool_start", "name": "mcp_tool", "query": "GitHub", "direct": direct},
                run=None,  # type: ignore[arg-type]
            )
        ]


class ToolsApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        app.dependency_overrides[require_user] = lambda: object()
        app.dependency_overrides[get_gmail] = lambda: _StatusStub(True)
        app.dependency_overrides[get_drive] = lambda: _StatusStub(False)
        app.dependency_overrides[get_mcp_store] = lambda: _McpStub()
        self.addCleanup(app.dependency_overrides.clear)
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost")
        )

    async def test_lists_builtin_and_mcp_tools_with_live_availability(self):
        res = await self.client.get("/api/tools")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        by_name = {t["name"]: t for t in body["tools"]}
        self.assertIn("find_files", by_name)
        self.assertIn("draft_email", by_name)
        self.assertIn("find_drive_files", by_name)
        self.assertIn("mcp_github_abc123__list_issues", by_name)

        self.assertTrue(by_name["find_files"]["available"])
        self.assertTrue(by_name["find_files"]["supports_direct"])
        self.assertTrue(by_name["find_emails"]["available"])
        self.assertEqual(by_name["draft_email"]["access"], "draft")
        self.assertFalse(by_name["find_drive_files"]["available"])

        mcp_tool = by_name["mcp_github_abc123__list_issues"]
        self.assertEqual(mcp_tool["source"], "mcp")
        self.assertEqual(mcp_tool["source_label"], "GitHub")
        self.assertEqual(mcp_tool["description"], "List repository issues")

        summary = body["summary"]
        self.assertEqual(summary["builtin"], 6)
        self.assertEqual(summary["mcp"], 1)
        self.assertEqual(summary["total"], 7)
        self.assertEqual(summary["available"], 5)
        self.assertTrue(summary["gmail_connected"])
        self.assertFalse(summary["drive_connected"])
