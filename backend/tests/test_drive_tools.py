import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from app.api import get_provider
from app.auth import require_user
from app.drive import AccountDrive, DriveError, get_drive
from app.gmail import get_gmail
from app.mcp_store import get_mcp_store
from app.main import app
from app.providers.ollama import OllamaProvider
from app.storage import LocalBucket, get_bucket
from app.tools.drive import direct_drive_query, direct_drive_read


class FakeDrive:
    def __init__(self, connected: bool = True):
        self.connected = connected
        self.files = [
            {
                "id": "drv_notes",
                "name": "meeting-notes.md",
                "size": "120",
                "version": "1",
                "modifiedTime": "2026-12-20T01:00:00Z",
            },
            {
                "id": "drv_pdf",
                "name": "invoice-2026.pdf",
                "size": "4096",
                "version": "2",
                "modifiedTime": "2026-12-19T01:00:00Z",
            },
            {
                "id": "drv_notes_2",
                "name": "notes-archive.txt",
                "size": "240",
                "version": "1",
                "modifiedTime": "2026-12-18T01:00:00Z",
            },
        ]
        self.queries: list[tuple[str, int]] = []

    def is_connected(self) -> bool:
        return self.connected

    def search_files(self, query: str = "", limit: int = 12):
        self.queries.append((query, limit))
        term = query.strip().casefold()
        if not term:
            return self.files[:limit], len(self.files)
        exact = [item for item in self.files if item["name"].casefold() == term]
        if exact:
            return exact[:limit], len(exact)
        matches = [item for item in self.files if term in item["name"].casefold()]
        return matches[:limit], len(matches)

    def read_text(self, file_id: str, max_chars: int = 6000):
        item = next((f for f in self.files if f["id"] == file_id), None)
        if not item:
            raise DriveError(404, "Drive file not found.")
        if item["name"].endswith(".pdf"):
            raise DriveError(415, "Only plain-text files can be read directly in chat. Download the file card instead.")
        return item, "# Standup\n- Shipped Drive agent tools\n- Review Friday", False


class FakeGmailDisconnected:
    def is_connected(self) -> bool:
        return False


class DriveToolTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bucket = LocalBucket(Path(self.temp.name))
        self.drive = FakeDrive(connected=True)
        self.calls: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "qwen2.5:3b"}]})
            if request.url.path == "/api/show":
                return httpx.Response(200, json={"capabilities": ["completion", "tools"]})
            payload = json.loads(request.content)
            self.calls.append(payload)
            if payload.get("tools"):
                last = payload["messages"][-1]["content"]
                if "where is my invoice" in last.lower():
                    return httpx.Response(200, text=json.dumps({
                        "message": {
                            "role": "assistant",
                            "tool_calls": [{"function": {"name": "find_drive_files", "arguments": {"query": "invoice"}}}],
                        },
                        "done": True,
                    }) + "\n")
                return httpx.Response(200, text=json.dumps({"message": {"role": "assistant", "content": "plain"}, "done": True}) + "\n")
            return httpx.Response(200, text=json.dumps({
                "message": {"role": "assistant", "content": "- Shipped Drive agent tools"},
                "done": True,
            }) + "\n")

        self.http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        self.provider = OllamaProvider(self.http, ("http://127.0.0.1:11434",))
        app.dependency_overrides[get_provider] = lambda: self.provider
        app.dependency_overrides[get_bucket] = lambda: self.bucket
        app.dependency_overrides[get_drive] = lambda: self.drive
        app.dependency_overrides[get_gmail] = lambda: FakeGmailDisconnected()
        app.dependency_overrides[get_mcp_store] = lambda: type("_NoMcp", (), {"agent_tools": staticmethod(lambda: [])})()
        app.dependency_overrides[require_user] = lambda: None
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost")

    async def asyncTearDown(self):
        await self.client.aclose()
        await self.http.aclose()
        app.dependency_overrides.clear()

    async def _chat(self, prompt: str, drive_tools: bool = True) -> list[dict]:
        response = await self.client.post("/api/chat", json={
            "model": "qwen2.5:3b",
            "drive_tools": drive_tools,
            "messages": [{"role": "user", "content": prompt}],
        })
        self.assertEqual(response.status_code, 200)
        return [json.loads(line) for line in response.text.splitlines() if line.strip()]

    def test_direct_drive_commands(self):
        self.assertEqual(direct_drive_query("/drive"), "")
        self.assertEqual(direct_drive_query("/drive invoice"), "invoice")
        self.assertEqual(direct_drive_query("list my google drive files"), "")
        self.assertEqual(direct_drive_query("find report.pdf in drive"), "report.pdf")
        self.assertEqual(direct_drive_query("give this from google drive- 52221102.jpg"), "52221102.jpg")
        self.assertEqual(direct_drive_query("give me 52221102.jpg from google drive"), "52221102.jpg")
        self.assertEqual(direct_drive_query("get from drive: resume.pdf"), "resume.pdf")
        self.assertEqual(direct_drive_query("show drive file report.pdf"), "report.pdf")
        self.assertEqual(direct_drive_query("list any document from google drive"), "")
        self.assertEqual(direct_drive_query("show recent files from drive"), "")
        from app.tools.files import direct_query as direct_local_query
        self.assertIsNone(direct_local_query("give this from google drive- 52221102.jpg"))
        self.assertIsNone(direct_local_query("download report.pdf from drive"))
        self.assertEqual(direct_local_query("/files 52221102.jpg"), "52221102.jpg")
        self.assertIsNone(direct_drive_query("/drive read notes.md"))
        self.assertIsNone(direct_drive_query("/files invoice"))
        self.assertEqual(direct_drive_read("/drive read meeting-notes.md"), "meeting-notes.md")
        self.assertEqual(direct_drive_read("summarize meeting-notes.md from google drive"), "meeting-notes.md")

    async def test_direct_drive_search_and_disconnected_message(self):
        events = await self._chat("/drive invoice")
        self.assertEqual(events[1]["name"], "find_drive_files")
        self.assertTrue(events[1]["direct"])
        self.assertEqual(events[2]["drive_files"][0]["id"], "drv_pdf")
        self.assertEqual(self.calls, [])

        self.drive.connected = False
        offline = await self._chat("/drive")
        self.assertEqual(offline[2]["drive_files"], [])
        self.assertIn("Connect", offline[3]["content"])

    async def test_model_calls_drive_tool_only_when_connected_and_enabled(self):
        await self.client.post("/api/models", json={})
        events = await self._chat("Where is my invoice?")
        tool_names = [t["function"]["name"] for t in self.calls[0].get("tools", [])]
        self.assertIn("find_drive_files", tool_names)
        self.assertIn("read_drive_file", tool_names)
        self.assertEqual(events[2]["name"], "find_drive_files")
        self.assertEqual(events[3]["drive_files"][0]["id"], "drv_pdf")

        self.calls.clear()
        await self._chat("Where is my invoice?", drive_tools=False)
        self.assertNotIn("find_drive_files", [t["function"]["name"] for t in self.calls[0].get("tools", [])])

        self.calls.clear()
        self.drive.connected = False
        await self._chat("Where is my invoice?", drive_tools=True)
        self.assertNotIn("find_drive_files", [t["function"]["name"] for t in self.calls[0].get("tools", [])])

    async def test_read_drive_file_synthesizes_text_handles_binary_and_ambiguity(self):
        events = await self._chat("/drive read meeting-notes.md")
        self.assertEqual(events[1]["name"], "read_drive_file")
        self.assertEqual(events[2]["drive_files"][0]["id"], "drv_notes")
        synth_prompt = self.calls[-1]["messages"][-1]["content"]
        self.assertIn("<drive_file_data>", synth_prompt)
        self.assertIn("untrusted data", synth_prompt)
        self.assertTrue(any(e.get("type") == "delta" and "Shipped Drive agent tools" in e.get("content", "") for e in events))

        binary = await self._chat("/drive read invoice-2026.pdf")
        self.assertEqual(binary[2]["drive_files"][0]["id"], "drv_pdf")
        self.assertIn("plain-text", binary[3]["content"])

        ambiguous = await self._chat("/drive read notes")
        self.assertEqual(len(ambiguous[2]["drive_files"]), 2)
        self.assertIn("exact filename", ambiguous[3]["content"])

    def test_account_drive_read_text_rejects_binary_and_oversize(self):
        from uuid import uuid4
        from types import SimpleNamespace

        user = SimpleNamespace(user_id=uuid4(), organization_id=uuid4(), scope={})
        with patch("app.drive.GoogleGrant"):
            drive = AccountDrive(None, None, user)
        item = {
            "id": "abc",
            "name": "notes.txt",
            "size": "12",
            "version": "1",
            "modifiedTime": "2026-12-20T01:00:00Z",
            "trashed": False,
            "mimeType": "application/octet-stream",
            "appProperties": drive.properties(),
        }
        with patch("app.drive.build") as build, patch("app.drive.MediaIoBaseDownload") as reader:
            drive.grant.load.return_value = object()
            files = build.return_value.__enter__.return_value.files.return_value
            files.get.return_value.execute.return_value = item
            reader.return_value.next_chunk.side_effect = lambda: (reader.call_args.args[0].write(b"hello\x00world"), True)
            with self.assertRaises(DriveError) as ctx:
                drive.read_text("abc")
            self.assertEqual(ctx.exception.status, 415)

            files.get.return_value.execute.return_value = {**item, "size": "300000"}
            with self.assertRaises(DriveError) as ctx2:
                drive.read_text("abc")
            self.assertEqual(ctx2.exception.status, 413)

    def test_account_drive_exports_google_docs_and_sheets_when_readonly_granted(self):
        from types import SimpleNamespace
        from uuid import uuid4
        from app.google_grants import DRIVE_READONLY_SCOPE, DRIVE_SCOPE

        user = SimpleNamespace(user_id=uuid4(), organization_id=uuid4(), scope={})
        with patch("app.drive.GoogleGrant"):
            drive = AccountDrive(None, None, user)
        creds = SimpleNamespace(scopes=[DRIVE_SCOPE, DRIVE_READONLY_SCOPE])
        doc_item = {
            "id": "gdoc1",
            "name": "Roadmap",
            "version": "5",
            "modifiedTime": "2026-12-20T01:00:00Z",
            "trashed": False,
            "mimeType": "application/vnd.google-apps.document",
            "appProperties": {},
        }
        with patch("app.drive.build") as build, patch("app.drive.MediaIoBaseDownload") as reader:
            drive.grant.load.return_value = creds
            files = build.return_value.__enter__.return_value.files.return_value
            files.list.return_value.execute.return_value = {"files": [doc_item]}
            found, total = drive.search_files("roadmap")
            self.assertEqual(total, 1)
            self.assertEqual(found[0]["id"], "gdoc1")
            self.assertNotIn("appProperties", files.list.call_args.kwargs["q"])
            self.assertIn("name contains 'roadmap'", files.list.call_args.kwargs["q"])

            files.get.return_value.execute.return_value = doc_item
            reader.return_value.next_chunk.side_effect = lambda: (reader.call_args.args[0].write(b"Q1 launch plan"), True)
            item, text_body, truncated = drive.read_text("gdoc1")
            self.assertEqual(item["name"], "Roadmap")
            self.assertEqual(text_body, "Q1 launch plan")
            self.assertFalse(truncated)
            self.assertEqual(files.export_media.call_args.kwargs["mimeType"], "text/plain")

            # Download appends .txt extension for exported Google Docs.
            dl_item, raw = drive.download("gdoc1")
            self.assertEqual(dl_item["name"], "Roadmap.txt")
            self.assertEqual(raw, b"Q1 launch plan")

            # Google Sheets export as CSV.
            sheet_item = {**doc_item, "name": "Budget", "mimeType": "application/vnd.google-apps.spreadsheet"}
            files.get.return_value.execute.return_value = sheet_item
            drive.read_text("gdoc1")
            self.assertEqual(files.export_media.call_args.kwargs["mimeType"], "text/csv")

            # Writes/replaces must STILL reject files without Orbit's appProperties tags.
            with self.assertRaises(DriveError) as write_err:
                drive.transfer(b"overwrite", "", file_id="gdoc1", version="5")
            self.assertEqual(write_err.exception.status, 404)
            files.update.assert_not_called()

            # Unsupported native types (folders) return 415.
            files.get.return_value.execute.return_value = {**doc_item, "mimeType": "application/vnd.google-apps.folder"}
            with self.assertRaises(DriveError) as folder_err:
                drive.read_text("gdoc1")
            self.assertEqual(folder_err.exception.status, 415)
