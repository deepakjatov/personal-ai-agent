import base64
import json
import tempfile
import unittest
from pathlib import Path

import httpx

from app.api import get_provider
from app.auth import require_user
from app.drive import get_drive
from app.mcp_store import get_mcp_store
from app.storage import get_bucket
from app.gmail import (
    EmailActionResult,
    EmailDetail,
    EmailError,
    EmailStatus,
    EmailSummary,
    _extract_body,
    _oauth_redirect_config,
    get_gmail,
)
from app.main import app
from app.providers.ollama import OllamaProvider
from app.tools.email import direct_email_query, direct_summarize_query


class FakeGmail:
    def __init__(self, connected: bool = True, allow_send: bool = True):
        self.connected = connected
        self.allow_send = allow_send
        self.queries: list[tuple[str, int]] = []
        self.drafts: list[tuple[str, str, str]] = []
        self.sent_emails: list[tuple[str, str, str, str | None]] = []
        self.sample = EmailSummary(
            id="msg_123",
            thread_id="thr_1",
            sender="Alice <alice@example.com>",
            subject="Project update",
            date="Sat, 20 Dec 2026 01:00:00 +0530",
            snippet="Here is the quick summary...",
            unread=True,
        )

    def is_connected(self) -> bool:
        return self.connected

    def can_send(self) -> bool:
        return self.connected and self.allow_send

    def status(self) -> EmailStatus:
        return EmailStatus(
            configured=True,
            connected=self.connected,
            can_send=self.can_send(),
            email="alice@example.com" if self.connected else None,
            credentials_file="client_secret_test.json",
        )

    def disconnect(self) -> EmailStatus:
        self.connected = False
        return self.status()

    def search_messages(self, query: str = "", limit: int = 8) -> tuple[list[EmailSummary], int]:
        if not self.connected:
            raise EmailError(401, "Gmail is not connected yet.")
        self.queries.append((query, limit))
        if "none" in query.lower():
            return [], 0
        return [self.sample], 1

    def get_message(self, message_id: str) -> EmailDetail:
        if message_id != "msg_123":
            raise EmailError(400, "Invalid email message ID.")
        return EmailDetail(
            **self.sample.model_dump(),
            to="me@example.com",
            body="Full email body content.",
            truncated=False,
        )

    def create_draft(self, to: str, subject: str, body: str) -> EmailActionResult:
        if not self.can_send():
            raise EmailError(403, "Send/draft permission is not granted yet.")
        self.drafts.append((to, subject, body))
        return EmailActionResult(id="draft_1", status="drafted", to=to, subject=subject)

    def send_message(self, to: str, subject: str, body: str, draft_id: str | None = None) -> EmailActionResult:
        if not self.can_send():
            raise EmailError(403, "Send/draft permission is not granted yet.")
        self.sent_emails.append((to, subject, body, draft_id))
        return EmailActionResult(id="sent_1", status="sent", to=to, subject=subject)


class EmailTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.gmail = FakeGmail(connected=True, allow_send=True)
        self.sent = []
        self.force_tool = None

        def ollama(request):
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "example"}]})
            if request.url.path == "/api/show":
                return httpx.Response(200, json={"capabilities": ["completion", "tools"]})
            payload = json.loads(request.content)
            self.sent.append(payload)
            if self.force_tool and payload.get("tools"):
                message = {"tool_calls": [{"function": self.force_tool}]}
            elif not payload.get("tools"):
                message = {"content": "- Bullet summary of Project update."}
            else:
                message = {"content": "Plain chat"}
                if any(t["function"]["name"] == "find_emails" for t in payload.get("tools") or []):
                    message = {"tool_calls": [{"function": {"name": "find_emails", "arguments": {"query": "is:unread", "limit": 5}}}]}
            return httpx.Response(200, json={"message": message, "done": True, "eval_count": 6})

        client = await self.enterAsyncContext(httpx.AsyncClient(transport=httpx.MockTransport(ollama)))
        provider = OllamaProvider(client)
        app.dependency_overrides[get_provider] = lambda: provider
        app.dependency_overrides[require_user] = lambda: object()
        app.dependency_overrides[get_bucket] = lambda: None
        app.dependency_overrides[get_gmail] = lambda: self.gmail
        app.dependency_overrides[get_drive] = lambda: FakeGmail(connected=False)
        app.dependency_overrides[get_mcp_store] = lambda: type("_NoMcp", (), {"agent_tools": staticmethod(lambda: [])})()
        self.addCleanup(app.dependency_overrides.clear)
        self.api = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost"
        ))

    async def chat(self, prompt: str, email_tools: bool = True):
        response = await self.api.post("/api/chat", json={
            "model": "example",
            "messages": [{"role": "user", "content": prompt}],
            "email_tools": email_tools,
        })
        self.assertEqual(response.status_code, 200)
        return [json.loads(line) for line in response.iter_lines()]

    async def test_email_api_status_list_read_and_disconnect(self):
        status = (await self.api.get("/api/email/status")).json()
        self.assertTrue(status["connected"])
        self.assertTrue(status["can_send"])
        self.assertEqual(status["email"], "alice@example.com")

        listed = (await self.api.get("/api/email/messages", params={"q": "is:unread"})).json()
        self.assertEqual(listed["total"], 1)
        self.assertEqual(listed["emails"][0]["subject"], "Project update")

        detail = (await self.api.get("/api/email/messages/msg_123")).json()
        self.assertEqual(detail["body"], "Full email body content.")

        disconnected = (await self.api.post("/api/email/disconnect")).json()
        self.assertFalse(disconnected["connected"])

    async def test_direct_email_commands_and_limit(self):
        events = await self.chat("give latest 5 emails")
        self.assertEqual(events[1]["type"], "tool_start")
        self.assertEqual(events[1]["name"], "find_emails")
        self.assertTrue(events[1]["direct"])
        self.assertEqual(self.gmail.queries[-1], ("", 5))
        self.assertEqual(self.sent, [])

        await self.chat("/email unread 3")
        self.assertEqual(self.gmail.queries[-1], ("is:unread", 3))
        self.assertIsNone(direct_email_query("How does email encryption work?"))

    async def test_summarize_emails_streams_model_digest_after_cards(self):
        events = await self.chat("summarize my latest 4 emails")
        self.assertEqual(events[1]["name"], "summarize_emails")
        self.assertTrue(events[1]["direct"])
        self.assertEqual(self.gmail.queries[-1], ("", 4))
        self.assertEqual(events[2]["emails"][0]["id"], "msg_123")
        self.assertEqual(events[3]["type"], "generating")
        self.assertIn("Bullet summary", "".join(e.get("content", "") for e in events if e["type"] == "delta"))
        self.assertEqual(events[-1]["type"], "done")
        self.assertIn("<email_data>", self.sent[-1]["messages"][-1]["content"])
        self.assertEqual(direct_summarize_query("/email summary unread 6"), ("is:unread", 6))

    async def test_single_email_summarize_endpoint(self):
        response = await self.api.post(
            "/api/email/messages/msg_123/summarize",
            json={"model": "example"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Bullet summary", response.json()["summary"])

    async def test_draft_tool_never_sends_and_api_validates_drafts_and_sends(self):
        self.force_tool = {
            "name": "draft_email",
            "arguments": {"to": "bob@example.com", "subject": "Hello Bob", "body": "Checking in!"},
        }
        await self.api.post("/api/models", json={})
        events = await self.chat("Draft a quick email to bob@example.com saying hello")
        self.assertEqual(events[2]["name"], "draft_email")
        self.assertEqual(events[3]["draft"]["status"], "pending")
        self.assertEqual(self.gmail.drafts, [])
        self.assertEqual(self.gmail.sent_emails, [])

        bad = await self.api.post("/api/email/send", json={"to": "not-an-email", "subject": "Hi", "body": "Body"})
        self.assertEqual(bad.status_code, 422)

        saved = await self.api.post("/api/email/drafts", json={
            "to": "Bob <bob@example.com>", "subject": "Hello\r\nBob", "body": "Checking in!",
        })
        self.assertEqual(saved.status_code, 201)
        self.assertEqual(saved.json()["status"], "drafted")
        self.assertEqual(self.gmail.drafts[-1][0], "Bob <bob@example.com>")
        self.assertEqual(self.gmail.drafts[-1][1], "Hello Bob")

        sent = await self.api.post("/api/email/send", json={
            "to": "bob@example.com", "subject": "Hello Bob", "body": "Updated body", "draft_id": "draft_1",
        })
        self.assertEqual(sent.status_code, 200)
        self.assertEqual(sent.json()["status"], "sent")
        self.assertEqual(self.gmail.sent_emails[-1], ("bob@example.com", "Hello Bob", "Updated body", "draft_1"))

        self.gmail.allow_send = False
        denied = await self.api.post("/api/email/send", json={
            "to": "bob@example.com", "subject": "Hi", "body": "Blocked",
        })
        self.assertEqual(denied.status_code, 403)

    async def test_model_calls_find_emails_only_when_connected_and_enabled(self):
        await self.api.post("/api/models", json={})
        events = await self.chat("Any important messages?")
        self.assertEqual([e["type"] for e in events],
                         ["accepted", "generating", "tool_start", "tool_result", "delta", "done"])
        self.assertEqual(events[2]["name"], "find_emails")
        self.assertFalse(events[2]["direct"])
        self.assertEqual(self.gmail.queries[-1], ("is:unread", 5))

        await self.chat("Any important messages?", email_tools=False)
        self.assertFalse(any(t["function"]["name"] == "find_emails" for t in self.sent[-1].get("tools") or []))

        self.gmail.connected = False
        await self.chat("Any important messages?", email_tools=True)
        self.assertFalse(any(t["function"]["name"] == "find_emails" for t in self.sent[-1].get("tools") or []))

    def test_extract_body_prefers_plain_and_strips_html_fallback(self):
        plain = base64.urlsafe_b64encode(b"Hello plain world").decode().rstrip("=")
        html_raw = base64.urlsafe_b64encode(b"<style>x{}</style><p>Hello <b>HTML</b></p>").decode().rstrip("=")
        text, truncated = _extract_body({
            "mimeType": "multipart/alternative",
            "parts": [
                {"mimeType": "text/html", "body": {"data": html_raw}},
                {"mimeType": "text/plain", "body": {"data": plain}},
            ],
        })
        self.assertEqual(text, "Hello plain world")
        self.assertFalse(truncated)

        fallback, _ = _extract_body({"mimeType": "text/html", "body": {"data": html_raw}})
        self.assertEqual(fallback, "Hello HTML")

    def test_oauth_redirect_config_handles_installed_and_web_clients(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            installed = root / "installed.json"
            installed.write_text(json.dumps({"installed": {"client_id": "x"}}), encoding="utf-8")
            self.assertEqual(_oauth_redirect_config(installed), ("127.0.0.1", 0, True))

            web_default = root / "web_default.json"
            web_default.write_text(json.dumps({"web": {"client_id": "x"}}), encoding="utf-8")
            self.assertEqual(_oauth_redirect_config(web_default), ("127.0.0.1", 8765, True))

            web_custom = root / "web_custom.json"
            web_custom.write_text(
                json.dumps({"web": {"redirect_uris": ["http://localhost:9000/"]}}),
                encoding="utf-8",
            )
            self.assertEqual(_oauth_redirect_config(web_custom), ("localhost", 9000, True))
