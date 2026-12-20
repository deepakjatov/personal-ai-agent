import json
import tempfile
import unittest
from pathlib import Path

import httpx

from app.api import get_provider
from app.auth import require_user
from app.drive import get_drive
from app.gmail import get_gmail
from app.mcp_store import get_mcp_store
from app.main import app
from app.providers.ollama import OllamaProvider
from app.storage import LocalBucket, get_bucket
from app.tools.files import direct_query


class _NoGmail:
    def is_connected(self) -> bool:
        return False


class _NoMcp:
    def agent_tools(self):
        return []


class FileTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.bucket = LocalBucket(self.root / "data", limit=32)
        self.sent = []

        def ollama(request):
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "example"}]})
            if request.url.path == "/api/show":
                return httpx.Response(200, json={"capabilities": ["completion", "tools"]})
            payload = json.loads(request.content)
            self.sent.append(payload)
            message = {"content": "Plain chat"}
            if payload.get("tools"):
                message = {"tool_calls": [{"function": {"name": "find_files", "arguments": {"query": "invoice"}}}]}
            return httpx.Response(200, json={"message": message, "done": True, "eval_count": 6})

        client = await self.enterAsyncContext(httpx.AsyncClient(transport=httpx.MockTransport(ollama)))
        provider = OllamaProvider(client)
        app.dependency_overrides[get_provider] = lambda: provider
        app.dependency_overrides[require_user] = lambda: object()
        app.dependency_overrides[get_bucket] = lambda: self.bucket
        app.dependency_overrides[get_gmail] = lambda: _NoGmail()
        app.dependency_overrides[get_drive] = lambda: _NoGmail()
        app.dependency_overrides[get_mcp_store] = lambda: _NoMcp()
        self.addCleanup(app.dependency_overrides.clear)
        self.api = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost"
        ))

    async def upload(self, name, content):
        return await self.api.put("/api/files", params={"name": name}, content=content,
                                  headers={"Content-Type": "application/octet-stream"})

    async def chat(self, prompt, enabled=True):
        response = await self.api.post("/api/chat", json={
            "model": "example", "messages": [{"role": "user", "content": prompt}], "file_tools": enabled,
        })
        self.assertEqual(response.status_code, 200)
        return [json.loads(line) for line in response.iter_lines()]

    async def test_binary_download_and_no_overwrite(self):
        name = "旅費 & #1.pdf"
        content = b"\x00\xfe%PDF-1.5"
        result = await self.upload(name, content)
        self.assertEqual(result.status_code, 201, result.text)
        self.assertEqual((await self.upload(name, b"replace")).status_code, 409)
        listed = (await self.api.get("/api/files")).json()
        self.assertEqual(listed["files"], [result.json()])
        self.assertEqual(listed["max_bytes"], 32)
        params = {"name": name, "version": result.json()["version"]}
        download = await self.api.get("/api/files/download", params=params)
        self.assertEqual(download.content, content)
        self.assertIn("attachment", download.headers["content-disposition"])
        self.assertEqual(download.headers["x-content-type-options"], "nosniff")
        (self.bucket.root / name).write_bytes(b"changed")
        self.assertEqual((await self.api.get("/api/files/download", params=params)).status_code, 409)

    async def test_path_and_device_names(self):
        for name in ("../escape", r"..\escape", r"C:\Windows\file", "folder/file", ".env", "x:stream",
                     "LPT1.txt", "CON", "test. ", "bad\x00file", ".gitkeep"):
            with self.subTest(name=name):
                self.assertEqual((await self.upload(name, b"!")).status_code, 400)
                result = await self.api.get("/api/files/download", params={"name": name})
                self.assertEqual(result.status_code, 400)
        self.assertFalse((self.root / "escape").exists())

    async def test_incomplete_uploads_are_hidden_and_cleaned(self):
        async def overflow():
            yield b"123"
            self.assertEqual(self.bucket.files(), [])
            yield b"4" * 30

        self.assertEqual((await self.upload("large.bin", b"5" * 33)).status_code, 413)
        self.assertEqual((await self.upload("large.bin", overflow())).status_code, 413)
        self.assertEqual(list(self.bucket.root.iterdir()), [])

    async def test_only_regular_top_level_files(self):
        self.bucket.prepare()
        (self.bucket.root / "private").mkdir()
        (self.bucket.root / ".gitkeep").touch()
        (self.bucket.root / "manual.txt").write_text("OK")
        self.assertEqual([item.name for item in self.bucket.files()], ["manual.txt"])
        for name in ("private", "missing.txt"):
            self.assertEqual((await self.api.get("/api/files/download", params={"name": name})).status_code, 404)

    async def test_direct_request_without_model(self):
        await self.upload("March invoice.pdf", b"abc")
        await self.upload("notes.txt", b"def")
        for prompt in ("Give me March invoice.pdf", "/files INVOICE", "/files .pdf"):
            events = await self.chat(prompt)
            self.assertTrue(events[1]["direct"])
            self.assertEqual(events[2]["files"][0]["name"], "March invoice.pdf")
            self.assertEqual(events[2]["total"], 1)
            self.assertEqual(events[-1]["finish_reason"], "tool")
        self.assertEqual((await self.chat("List my files"))[2]["total"], 2)
        self.assertEqual((await self.chat("/files absent"))[2]["files"], [])
        self.assertEqual(self.sent, [])
        self.assertIsNone(direct_query("How can I create a file in Python?"))

    async def test_model_calls_tool_and_toggle_blocks_it(self):
        await self.upload("invoice-1.csv", b"never put this in chat")
        await self.api.post("/api/models", json={})
        events = await self.chat("Pull up my last bill")
        self.assertEqual(self.sent[0]["tools"][0]["function"]["name"], "find_files")
        self.assertEqual([e["type"] for e in events],
                         ["accepted", "generating", "tool_start", "tool_result", "delta", "done"])
        self.assertFalse(events[2]["direct"])
        self.assertEqual(events[3]["files"][0]["name"], "invoice-1.csv")
        self.assertNotIn("never put this", str(events) + str(self.sent))
        disabled = await self.chat("list my files", enabled=False)
        self.assertNotIn("tools", self.sent[-1])
        self.assertNotIn("tool_result", str(disabled))
