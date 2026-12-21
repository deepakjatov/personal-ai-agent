"""Unit tests for OpenAI, Gemini, Mistral providers and multi-provider routing."""

import json
import unittest

import httpx

from app.api import get_provider
from app.auth import require_user
from app.drive import get_drive
from app.gmail import get_gmail
from app.main import app
from app.mcp_store import get_mcp_store
from app.provider_keys import get_provider_keys, mask_key
from app.providers import ProviderError, ToolCall, Usage
from app.providers.gemini import _convert_tools
from app.providers.router import MultiProvider
from app.schemas import ChatRequest, Connection, Message
from app.storage import get_bucket


class _Disconnected:
    def is_connected(self) -> bool:
        return False


class _NoMcp:
    def agent_tools(self):
        return []


class _FakeKeys:
    def __init__(self, keys: dict[str, str]):
        self._keys = keys

    def resolve(self, provider: str) -> str | None:
        return self._keys.get(provider)


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.requests: list[httpx.Request] = []
        self.handler = lambda req: httpx.Response(200, json={"data": []})
        self.keys = {
            "openai": "sk-test-1234567890",
            "gemini": "AIza-test-1234567890",
            "mistral": "mis-test-1234567890",
            "groq": "gsk_test_1234567890",
        }

        def dispatch(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            return self.handler(request)

        async def provider():
            async with httpx.AsyncClient(transport=httpx.MockTransport(dispatch)) as client:
                yield MultiProvider(client, ("http://127.0.0.1:11434",))

        app.dependency_overrides[get_provider] = provider
        app.dependency_overrides[get_provider_keys] = lambda: _FakeKeys(self.keys)
        app.dependency_overrides[require_user] = lambda: object()
        app.dependency_overrides[get_bucket] = lambda: None
        app.dependency_overrides[get_gmail] = lambda: _Disconnected()
        app.dependency_overrides[get_drive] = lambda: _Disconnected()
        app.dependency_overrides[get_mcp_store] = lambda: _NoMcp()
        self.addCleanup(app.dependency_overrides.clear)
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost")
        )

    def test_mask_key(self):
        self.assertEqual(mask_key("sk-abcdefgh1234"), "sk-…1234")
        self.assertEqual(mask_key("short"), "••••")

    def test_connection_allows_cloud_without_loopback_validation(self):
        conn = Connection(provider="openai", endpoint="not-used")
        self.assertEqual(conn.provider, "openai")
        with self.assertRaises(ValueError):
            Connection(provider="ollama", endpoint="https://example.org")

    def test_gemini_schema_sanitizer(self):
        tools = [{
            "type": "function",
            "function": {
                "name": "find_files",
                "description": "Search files",
                "parameters": {
                    "$schema": "https://json-schema.org/draft/2020-12/schema",
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "query": {"type": ["string", "null"], "default": ""},
                    },
                    "required": ["query", "missing"],
                },
            },
        }]
        converted = _convert_tools(tools)
        params = converted[0]["functionDeclarations"][0]["parameters"]
        self.assertNotIn("$schema", params)
        self.assertNotIn("additionalProperties", params)
        self.assertEqual(params["type"], "OBJECT")
        self.assertEqual(params["properties"]["query"]["type"], "STRING")
        self.assertTrue(params["properties"]["query"]["nullable"])
        self.assertEqual(params["required"], ["query"])

    async def test_openai_models_filter_and_sort(self):
        self.handler = lambda req: httpx.Response(200, json={"data": [
            {"id": "text-embedding-3-large", "owned_by": "openai"},
            {"id": "whisper-1", "owned_by": "openai"},
            {"id": "gpt-4o-mini", "owned_by": "openai"},
            {"id": "gpt-5-mini", "owned_by": "openai"},
        ]})
        res = await self.client.post("/api/models", json={"provider": "openai"})
        self.assertEqual(res.status_code, 200)
        names = [m["name"] for m in res.json()]
        self.assertEqual(names, ["gpt-5-mini", "gpt-4o-mini"])
        self.assertEqual(self.requests[0].headers["authorization"], "Bearer sk-test-1234567890")

    async def test_openai_reasoning_payload_and_tool_call_stream(self):
        sse = "\n".join([
            'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"name":"find_","arguments":"{\\"que"}}]}}]}',
            'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"name":"files","arguments":"ry\\":\\"pdf\\"}"}}]},"finish_reason":"tool_calls"}]}',
            'data: {"usage":{"prompt_tokens":20,"completion_tokens":8},"choices":[]}',
            "data: [DONE]",
        ])
        self.handler = lambda req: httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})
        req = ChatRequest(
            provider="openai",
            model="gpt-5-mini",
            system="You are Orbit.",
            messages=[Message(role="user", content="Find pdf files")],
        )
        tools = [{"type": "function", "function": {"name": "find_files", "description": "d", "parameters": {"type": "object", "properties": {}}}}]
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: (self.requests.append(r) or self.handler(r)))) as c:
            router = MultiProvider(c)
            out = [item async for item in router.generate(req, tools, api_key="sk-test-1234567890")]
        self.assertEqual(out[0], ToolCall("find_files", {"query": "pdf"}))
        self.assertEqual(out[1], Usage(20, 8, None, "tool_calls"))
        body = json.loads(self.requests[-1].content)
        self.assertIn("max_completion_tokens", body)
        self.assertNotIn("max_tokens", body)
        self.assertNotIn("temperature", body)

    async def test_mistral_models_and_stream_with_seed(self):
        self.handler = lambda req: (
            httpx.Response(200, json={"data": [
                {"id": "mistral-embed"},
                {"id": "mistral-small-latest"},
                {"id": "mistral-large-latest"},
            ]}) if req.url.path == "/v1/models" else httpx.Response(
                200,
                text="\n".join([
                    'data: {"choices":[{"delta":{"content":"Hi"}}]}',
                    'data: {"choices":[{"delta":{"content":"!"},"finish_reason":"stop"}],"usage":{"prompt_tokens":5,"completion_tokens":2}}',
                    "data: [DONE]",
                ]),
                headers={"content-type": "text/event-stream"},
            )
        )
        models = await self.client.post("/api/models", json={"provider": "mistral"})
        self.assertEqual([m["name"] for m in models.json()], ["mistral-large-latest", "mistral-small-latest"])
        res = await self.client.post("/api/chat", json={
            "provider": "mistral",
            "model": "mistral-small-latest",
            "messages": [{"role": "user", "content": "Hello"}],
            "options": {"seed": 7},
        })
        events = [json.loads(line) for line in res.iter_lines()]
        self.assertEqual([e["type"] for e in events], ["accepted", "generating", "delta", "delta", "done"])
        body = json.loads(self.requests[-1].content)
        self.assertEqual(body["random_seed"], 7)
        self.assertNotIn("stream_options", body)

    async def test_gemini_models_and_stream_with_tool_call(self):
        self.handler = lambda req: (
            httpx.Response(200, json={"models": [
                {"name": "models/text-embedding-004", "supportedGenerationMethods": ["embedContent"]},
                {"name": "models/gemini-2.5-flash", "displayName": "Gemini 2.5 Flash", "supportedGenerationMethods": ["generateContent"]},
            ]}) if req.url.path == "/v1beta/models" else httpx.Response(
                200,
                text="\n".join([
                    'data: {"candidates":[{"content":{"parts":[{"text":"thinking...","thought":true}]}}]}',
                    'data: {"candidates":[{"content":{"parts":[{"text":"Hello "}]}}]}',
                    'data: {"candidates":[{"content":{"parts":[{"text":"world"}]},"finishReason":"STOP"}],"usageMetadata":{"promptTokenCount":11,"candidatesTokenCount":2}}',
                ]),
                headers={"content-type": "text/event-stream"},
            )
        )
        models = await self.client.post("/api/models", json={"provider": "gemini"})
        self.assertEqual([m["name"] for m in models.json()], ["gemini-2.5-flash"])
        self.assertEqual(self.requests[0].headers["x-goog-api-key"], "AIza-test-1234567890")
        self.assertNotIn("AIza", str(self.requests[0].url))

        res = await self.client.post("/api/chat", json={
            "provider": "gemini",
            "model": "gemini-2.5-flash",
            "system": "Be helpful",
            "messages": [{"role": "user", "content": "Say hi"}],
        })
        events = [json.loads(line) for line in res.iter_lines()]
        deltas = [e["content"] for e in events if e["type"] == "delta"]
        self.assertEqual(deltas, ["Hello ", "world"])
        self.assertEqual(events[-1]["input_tokens"], 11)
        self.assertEqual(events[-1]["output_tokens"], 2)

    async def test_missing_api_key_returns_clear_error(self):
        self.keys = {}
        res = await self.client.post("/api/models", json={"provider": "openai"})
        self.assertEqual(res.status_code, 502)
        self.assertIn("API key", res.json()["detail"])

    async def test_unauthorized_never_leaks_key(self):
        self.handler = lambda req: httpx.Response(401, json={"error": {"message": "bad key"}})
        async with httpx.AsyncClient(transport=httpx.MockTransport(self.handler)) as c:
            router = MultiProvider(c)
            with self.assertRaises(ProviderError) as ctx:
                await router.models("", provider="openai", api_key="sk-secret-value-xyz")
        self.assertNotIn("sk-secret-value-xyz", str(ctx.exception))
        self.assertIn("Settings", str(ctx.exception))

    async def test_groq_models_and_stream_with_x_groq_usage(self):
        self.handler = lambda req: (
            httpx.Response(200, json={"data": [
                {"id": "whisper-large-v3"},
                {"id": "meta-llama/llama-guard-4-12b"},
                {"id": "llama-3.3-70b-versatile"},
                {"id": "openai/gpt-oss-20b"},
            ]}) if req.url.path == "/openai/v1/models" else httpx.Response(
                200,
                text="\n".join([
                    'data: {"choices":[{"delta":{"content":"Fast "}}]}',
                    'data: {"choices":[{"delta":{"content":"reply"},"finish_reason":"stop"}],"x_groq":{"usage":{"prompt_tokens":12,"completion_tokens":3}}}',
                    "data: [DONE]",
                ]),
                headers={"content-type": "text/event-stream"},
            )
        )
        models = await self.client.post("/api/models", json={"provider": "groq"})
        self.assertEqual([m["name"] for m in models.json()], ["llama-3.3-70b-versatile", "openai/gpt-oss-20b"])
        self.assertEqual(str(self.requests[0].url), "https://api.groq.com/openai/v1/models")
        self.assertEqual(self.requests[0].headers["authorization"], "Bearer gsk_test_1234567890")

        res = await self.client.post("/api/chat", json={
            "provider": "groq",
            "model": "llama-3.3-70b-versatile",
            "messages": [{"role": "user", "content": "Hi"}],
            "options": {"seed": 42},
        })
        events = [json.loads(line) for line in res.iter_lines()]
        self.assertEqual([e["type"] for e in events], ["accepted", "generating", "delta", "delta", "done"])
        self.assertEqual(events[-1]["input_tokens"], 12)
        self.assertEqual(events[-1]["output_tokens"], 3)
        body = json.loads(self.requests[-1].content)
        self.assertEqual(body["seed"], 42)
        self.assertNotIn("random_seed", body)
        self.assertNotIn("stream_options", body)
