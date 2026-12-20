"""Tests for the Streamable HTTP MCP client, per-workspace store, and chat adapter."""
import json
import os
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

import httpx
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.database import Config, database, migrate
from app.main import create_app
from app.mcp_client import McpClient, McpError, validate_mcp_url


def _mock_mcp_transport(requests_seen: list[dict], tools_pages: list[dict] | None = None, sse: bool = False):
    pages = tools_pages or [
        {
            "tools": [
                {
                    "name": "search_files",
                    "description": "Search Drive files.",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"query": {"type": "string"}},
                        "required": ["query"],
                    },
                },
                {
                    "name": "trash_file",
                    "description": "Move a file to trash.",
                    "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}},
                },
            ]
        }
    ]

    def respond(req_id: int, result: dict, session_id: str | None = "sess-1"):
        headers = {"Mcp-Session-Id": session_id} if session_id else {}
        envelope = {"jsonrpc": "2.0", "id": req_id, "result": result}
        if sse:
            body = f"event: message\ndata: {json.dumps(envelope)}\n\n"
            return httpx.Response(200, text=body, headers={**headers, "Content-Type": "text/event-stream"})
        return httpx.Response(200, json=envelope, headers=headers)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "DELETE":
            requests_seen.append({"method": "DELETE", "session": request.headers.get("mcp-session-id")})
            return httpx.Response(204)
        payload = json.loads(request.content)
        requests_seen.append({
            "method": payload.get("method"),
            "params": payload.get("params"),
            "auth": request.headers.get("authorization"),
            "session": request.headers.get("mcp-session-id"),
        })
        method = payload.get("method")
        if method == "initialize":
            return respond(payload["id"], {"protocolVersion": "2025-03-26", "capabilities": {"tools": {}}})
        if method == "notifications/initialized":
            return httpx.Response(202)
        if method == "tools/list":
            cursor = (payload.get("params") or {}).get("cursor")
            idx = int(cursor) if cursor else 0
            return respond(payload["id"], pages[idx])
        if method == "tools/call":
            args = (payload.get("params") or {}).get("arguments") or {}
            name = (payload.get("params") or {}).get("name")
            return respond(
                payload["id"],
                {"content": [{"type": "text", "text": f"Found invoice for query={args.get('query')} via {name}"}], "isError": False},
            )
        return httpx.Response(404)

    return httpx.MockTransport(handler)


class McpProtocolTests(unittest.IsolatedAsyncioTestCase):
    def test_url_validation(self):
        self.assertEqual(validate_mcp_url("https://drivemcp.googleapis.com/mcp/v1"), "https://drivemcp.googleapis.com/mcp/v1")
        self.assertEqual(validate_mcp_url("http://127.0.0.1:8787/mcp"), "http://127.0.0.1:8787/mcp")
        self.assertEqual(validate_mcp_url("http://localhost:9000/mcp"), "http://localhost:9000/mcp")
        for bad in (
            "http://example.com/mcp",
            "file:///etc/passwd",
            "https://user:pass@example.com/mcp",
            "https://169.254.169.254/latest/meta-data",
            "https://10.0.0.5/mcp",
            "https://example.com/mcp#frag",
        ):
            with self.assertRaises(McpError, msg=bad):
                validate_mcp_url(bad)

    async def test_handshake_pagination_and_sse_call(self):
        seen: list[dict] = []
        pages = [
            {"tools": [{"name": "alpha", "description": "A", "inputSchema": {"type": "object"}}], "nextCursor": "1"},
            {"tools": [{"name": "beta", "description": "B", "inputSchema": {"type": "object"}}]},
        ]
        client = McpClient("https://mcp.example/v1", token="tok-123", transport=_mock_mcp_transport(seen, pages, sse=True))
        tools = await client.list_tools()
        self.assertEqual([t.name for t in tools], ["alpha", "beta"])
        self.assertEqual([r["method"] for r in seen], ["initialize", "notifications/initialized", "tools/list", "tools/list", "DELETE"])
        self.assertEqual(seen[0]["auth"], "Bearer tok-123")
        self.assertEqual(seen[2]["session"], "sess-1")

        seen.clear()
        text_out, is_error = await client.call_tool("alpha", {"query": "invoice"})
        self.assertFalse(is_error)
        self.assertIn("invoice", text_out)
        self.assertEqual([r["method"] for r in seen], ["initialize", "notifications/initialized", "tools/call", "DELETE"])


@unittest.skipUnless(os.getenv("ORBIT_PG_TESTS") == "1", "Set ORBIT_PG_TESTS=1 with PostgreSQL running")
class McpIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        config = replace(Config.load(), client_id="test-client", client_secret="test-secret",
                         data=Path(temp.name) / "organizations", origin="http://127.0.0.1:5173")
        base = database(config)
        self.addCleanup(base.dispose)
        schema = "orbit_mcp_test_" + uuid4().hex
        with base.begin() as conn:
            conn.exec_driver_sql(f"CREATE SCHEMA {schema}")

        def cleanup():
            with base.begin() as conn:
                conn.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")

        self.addCleanup(cleanup)
        url = make_url(config.database_url).update_query_dict({"options": "-csearch_path=" + schema})
        self.config = replace(config, database_url=url.render_as_string(hide_password=False))
        self.app = create_app(self.config)
        await self.enterAsyncContext(self.app.router.lifespan_context(self.app))
        self.db = self.app.state.db
        migrate(self.db)
        self.a = await self._login("alice")
        self.b = await self._login("bob")

    async def _login(self, name: str):
        client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app), base_url="http://127.0.0.1:5173",
        ))
        res = await client.get("/api/auth/google/login", follow_redirects=False)
        from urllib.parse import parse_qs, urlsplit
        state = parse_qs(urlsplit(res.headers["location"]).query)["state"][0]
        nonce = parse_qs(urlsplit(res.headers["location"]).query)["nonce"][0]
        claims = {"sub": name, "email": f"{name}@example.com", "email_verified": True, "nonce": nonce, "name": name.title()}
        token = {"access_token": "acc", "id_token": "id", "scope": "openid email profile"}
        with patch("app.api.google.exchange", return_value=(claims, token)):
            done = await client.get(f"/api/auth/google/callback?state={state}&code=c", follow_redirects=False)
        self.assertEqual(done.status_code, 303)
        session = (await client.get("/api/auth/session")).json()
        client.headers["X-Orbit-Session"] = session["session"]
        return client

    async def test_mcp_server_crud_isolation_and_agent_execution(self):
        seen: list[dict] = []
        transport = _mock_mcp_transport(seen)

        with patch("app.mcp_client.McpClient._http", lambda s: httpx.AsyncClient(transport=transport)):
            created = await self.a.post("/api/mcp/servers", json={
                "name": "Drive MCP",
                "url": "https://drivemcp.googleapis.com/mcp/v1",
                "token": "super-secret-oauth-token",
            })
            self.assertEqual(created.status_code, 201)
            server = created.json()
            self.assertTrue(server["has_token"])
            self.assertNotIn("super-secret-oauth-token", json.dumps(server))
            self.assertEqual(server["enabled_tools"], [])
            self.assertEqual({t["name"] for t in server["cached_tools"]}, {"search_files", "trash_file"})

            # Stored token must be encrypted in PostgreSQL.
            with self.db.connect() as conn:
                raw_token = conn.scalar(text("SELECT encrypted_token FROM mcp_servers"))
                self.assertNotIn(b"super-secret-oauth-token", bytes(raw_token))

            # Bob cannot see or mutate Alice's MCP server.
            self.assertEqual((await self.b.get("/api/mcp/servers")).json()["servers"], [])
            self.assertEqual((await self.b.delete(f"/api/mcp/servers/{server['id']}")).status_code, 404)

            # Enable ONLY search_files (leaving trash_file disabled).
            updated = await self.a.patch(f"/api/mcp/servers/{server['id']}", json={"enabled_tools": ["search_files"]})
            self.assertEqual(updated.status_code, 200)
            self.assertEqual(updated.json()["enabled_tools"], ["search_files"])

            # Exercise full chat flow with mock Ollama calling the dynamically discovered MCP tool.
            ollama_calls: list[dict] = []

            def ollama_handler(request: httpx.Request) -> httpx.Response:
                if request.url.path == "/api/tags":
                    return httpx.Response(200, json={"models": [{"name": "qwen2.5:3b"}]})
                if request.url.path == "/api/show":
                    return httpx.Response(200, json={"capabilities": ["completion", "tools"]})
                payload = json.loads(request.content)
                ollama_calls.append(payload)
                if payload.get("tools"):
                    names = [t["function"]["name"] for t in payload["tools"]]
                    search_tool = next((n for n in names if n.endswith("__search_files")), None)
                    if search_tool:
                        return httpx.Response(200, text=json.dumps({
                            "message": {"role": "assistant", "tool_calls": [{"function": {"name": search_tool, "arguments": {"query": "invoice"}}}]},
                            "done": True,
                        }) + "\n")
                return httpx.Response(200, text=json.dumps({
                    "message": {"role": "assistant", "content": "I found your invoice."},
                    "done": True,
                }) + "\n")

            from app.providers.ollama import OllamaProvider
            async with httpx.AsyncClient(transport=httpx.MockTransport(ollama_handler)) as ollama_http:
                self.app.state.provider = OllamaProvider(ollama_http, ("http://127.0.0.1:11434",))
                await self.a.post("/api/models", json={})
                res = await self.a.post("/api/chat", json={
                    "model": "qwen2.5:3b",
                    "messages": [{"role": "user", "content": "Find my invoice in MCP"}],
                })
                self.assertEqual(res.status_code, 200)
                events = [json.loads(line) for line in res.text.splitlines() if line.strip()]
                tool_names = [t["function"]["name"] for t in ollama_calls[0]["tools"]]
                self.assertTrue(any(n.endswith("__search_files") for n in tool_names))
                self.assertFalse(any(n.endswith("__trash_file") for n in tool_names))
                self.assertTrue(any(e.get("type") == "tool_start" and e.get("name") == "mcp_tool" for e in events))
                result_event = next(e for e in events if e.get("type") == "tool_result")
                self.assertEqual(result_event["mcp_result"]["tool"], "search_files")
                self.assertTrue(result_event["mcp_result"]["ok"])
                synth_user_msg = ollama_calls[-1]["messages"][-1]["content"]
                self.assertIn("<mcp_tool_data>", synth_user_msg)
                self.assertIn("untrusted data", synth_user_msg)

                # mcp_tools=False prevents exposing MCP tools.
                ollama_calls.clear()
                await self.a.post("/api/chat", json={
                    "model": "qwen2.5:3b",
                    "mcp_tools": False,
                    "messages": [{"role": "user", "content": "Hi"}],
                })
                self.assertFalse(any(t["function"]["name"].startswith("mcp_") for t in ollama_calls[0].get("tools", [])))

            # Refresh prunes removed tools from enabled_tools.
            shrunk = _mock_mcp_transport(seen, tools_pages=[{"tools": [{"name": "other_tool", "inputSchema": {"type": "object"}}]}])
            with patch("app.mcp_client.McpClient._http", lambda s: httpx.AsyncClient(transport=shrunk)):
                refreshed = await self.a.post(f"/api/mcp/servers/{server['id']}/refresh")
                self.assertEqual(refreshed.status_code, 200)
                self.assertEqual(refreshed.json()["enabled_tools"], [])
                self.assertEqual([t["name"] for t in refreshed.json()["cached_tools"]], ["other_tool"])

            self.assertEqual((await self.a.delete(f"/api/mcp/servers/{server['id']}")).status_code, 204)
            self.assertEqual((await self.a.get("/api/mcp/servers")).json()["servers"], [])
