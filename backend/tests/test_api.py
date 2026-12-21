import json
import unittest

import httpx

from app.api import get_provider
from app.auth import require_user
from app.storage import get_bucket
from app.drive import get_drive
from app.gmail import get_gmail
from app.mcp_store import get_mcp_store
from app.main import app
from app.providers.ollama import OllamaProvider


class _NoGmail:
    def is_connected(self) -> bool:
        return False


class _NoMcp:
    def agent_tools(self):
        return []


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.payload = {
            "model": "example:3b",
            "messages": [{"role": "user", "content": "Hello"}],
        }
        self.requests = []
        self.response = httpx.Response(200, json={"models": []})

        def fake_server(request):
            self.requests.append(request)
            return self.response

        self.server = fake_server

        async def provider():
            async with httpx.AsyncClient(transport=httpx.MockTransport(self.server)) as client:
                yield OllamaProvider(client, ("http://127.0.0.1:11434", "http://127.0.0.1:1234"))

        app.dependency_overrides[get_provider] = provider
        app.dependency_overrides[require_user] = lambda: object()
        app.dependency_overrides[get_bucket] = lambda: None
        app.dependency_overrides[get_gmail] = lambda: _NoGmail()
        app.dependency_overrides[get_drive] = lambda: _NoGmail()
        app.dependency_overrides[get_mcp_store] = lambda: _NoMcp()
        self.addCleanup(app.dependency_overrides.clear)
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost"
        ))

    async def events(self):
        response = await self.client.post("/api/chat", json=self.payload)
        self.assertEqual(response.status_code, 200)
        self.assertIn("application/x-ndjson", response.headers["content-type"])
        return [json.loads(line) for line in response.iter_lines()]

    async def test_model_capabilities_and_local_filter(self):
        def respond(request):
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [
                    {"name": "chat"}, {"name": "vector"}, {"name": "other", "remote_host": "cloud"},
                ]})
            self.assertEqual(request.url.path, "/api/show")
            model = json.loads(request.content)["model"]
            self.assertNotEqual(model, "other")
            return httpx.Response(200, json={"capabilities": ["embedding" if model == "vector" else "completion"]})

        self.server = respond
        response = await self.client.post("/api/models", json={})
        self.assertEqual([m["name"] for m in response.json()], ["chat"])

    async def test_prompt_options_history_and_metrics(self):
        self.payload.update(system="Be brief", options={"temperature": 0.4, "seed": 0})
        self.payload["messages"] += [
            {"role": "assistant", "content": "Good morning"},
            {"role": "user", "content": "What did I say?"},
        ]
        chunks = [
            {"message": {"content": "你好"}},
            {"message": {"content": "!"}, "done": True, "eval_count": 4,
             "prompt_eval_count": 18, "eval_duration": 500_000_000},
        ]
        self.response = httpx.Response(200, text="\n".join(map(json.dumps, chunks)))
        events = await self.events()
        self.assertEqual([e["type"] for e in events], ["accepted", "generating", "delta", "delta", "done"])
        self.assertEqual(events[2]["content"], "你好")
        self.assertEqual(events[-1]["tokens_per_second"], 8)
        self.assertEqual(events[-1]["first_token_ms"], events[2]["elapsed_ms"])
        data = json.loads(self.requests[0].content)
        self.assertEqual(data["messages"][0], {"role": "system", "content": "Be brief"})
        self.assertEqual(data["messages"][1:], self.payload["messages"])
        self.assertEqual(data["options"]["seed"], 0)
        self.assertEqual(data["options"]["temperature"], 0.4)
        self.assertTrue(data["stream"])

    async def test_loopback_only(self):
        for endpoint in ("https://example.org", "http://localhost:0", "http://127.0.0.1:65536",
                         "http://localhost@remote", "http://localhost:11434/api"):
            with self.subTest(endpoint=endpoint):
                result = await self.client.post("/api/models", json={"endpoint": endpoint})
                self.assertEqual(result.status_code, 422)
        self.assertFalse(self.requests)
        await self.client.post("/api/models", json={"endpoint": "http://localhost:1234/"})
        self.assertEqual(str(self.requests[0].url), "http://127.0.0.1:1234/api/tags")

    async def test_custom_https_ollama_validates_ssrf_when_enabled(self):
        from unittest.mock import patch
        with patch.dict("os.environ", {"ORBIT_ALLOW_CUSTOM_OLLAMA": "1"}):
            for bad in (
                "http://example.org",
                "https://localhost",
                "https://127.0.0.1",
                "https://169.254.169.254",
                "https://10.0.0.5",
                "https://user:pass@ollama.example.org",
                "https://ollama.example.org/api",
            ):
                with self.subTest(bad=bad):
                    res = await self.client.post("/api/models", json={"endpoint": bad})
                    self.assertEqual(res.status_code, 422)
            from app.schemas import Connection
            self.assertEqual(
                Connection(endpoint="https://demo-tunnel.trycloudflare.com/").endpoint,
                "https://demo-tunnel.trycloudflare.com",
            )

    async def test_invalid_inputs_never_reach_provider(self):
        for changes in ({"messages": []}, {"messages": [{"role": "user", "content": "  "}]},
                        {"options": {"temperature": 3}}, {"options": {"foo": 10}},
                        {"messages": [{"role": "assistant", "content": "No user"}]}):
            response = await self.client.post("/api/chat", json=self.payload | changes)
            self.assertEqual(response.status_code, 422)
        self.assertFalse(self.requests)

    async def test_offline(self):
        def offline(request):
            raise httpx.ConnectError("Cannot connect", request=request)

        self.server = offline
        self.assertEqual((await self.client.post("/api/models", json={})).status_code, 502)
        self.assertIn("ollama serve", (await self.events())[-1]["message"])

    async def test_broken_stream(self):
        for data in ("bad-json", '{"message":{"content":"test"}}', '{"done":true}', '{"error":"no model"}'):
            with self.subTest(data=data):
                self.response = httpx.Response(200, text=data)
                self.assertEqual((await self.events())[-1]["type"], "error")

    async def test_missing_model(self):
        self.response = httpx.Response(404, json={"error": "Model missing"})
        self.assertEqual((await self.events())[-1]["message"], "Model missing")

    async def test_home_when_built(self):
        response = await self.client.get("/")
        if response.status_code == 404:
            self.skipTest("Run npm run build first")
        self.assertIn("Orbit", response.text)
        self.assertEqual((await self.client.get("/api/health")).json()["status"], "ok")
