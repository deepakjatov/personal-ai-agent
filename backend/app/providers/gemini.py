"""Streaming provider for the Google Gemini REST API (pure httpx SSE)."""

import json
from collections.abc import AsyncIterator
from contextlib import contextmanager

import httpx

from app.providers import ProviderError, ToolCall, Usage
from app.schemas import ChatRequest, ModelInfo

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
_EXCLUDED_TOKENS = ("embedding", "imagen", "veo", "tts", "aqa", "robotics", "computer-use", "audio", "live")
_PRIORITY_PREFIXES = ("gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-pro", "gemini-1.5-flash")
_ALLOWED_SCHEMA_KEYS = {"type", "description", "enum", "properties", "required", "items", "nullable", "format"}


def _extract_error(response: httpx.Response) -> str:
    if response.status_code in {401, 403}:
        return "Gemini rejected the API key or denied access. Check your key in Settings."
    if response.status_code == 429:
        return "Gemini rate limit or quota exceeded. Try again shortly."
    if "application/json" in response.headers.get("content-type", ""):
        try:
            body = response.json()
        except ValueError:
            body = {}
        err = body.get("error")
        if isinstance(err, dict) and err.get("message"):
            return str(err["message"])[:400]
    return f"Gemini returned HTTP {response.status_code}. Check your API key and model."


@contextmanager
def _provider_errors():
    try:
        yield
    except httpx.TimeoutException as exc:
        raise ProviderError("Gemini timed out. Try again or use a faster model.") from exc
    except httpx.HTTPStatusError as exc:
        raise ProviderError(_extract_error(exc.response)) from exc
    except httpx.RequestError as exc:
        raise ProviderError("Can't reach Gemini. Check network connectivity and retry.") from exc
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise ProviderError("Unexpected response from Gemini.") from exc


def _sanitize_schema(node):
    """Convert standard JSON Schema into the subset accepted by Gemini functionDeclarations."""
    if not isinstance(node, dict):
        return {"type": "STRING"}
    result: dict = {}
    raw_type = node.get("type")
    if isinstance(raw_type, list):
        non_null = [t for t in raw_type if t != "null"]
        if "null" in raw_type:
            result["nullable"] = True
        raw_type = non_null[0] if non_null else "string"
    if isinstance(raw_type, str):
        result["type"] = raw_type.upper()
    if "description" in node and isinstance(node["description"], str):
        result["description"] = node["description"]
    if "enum" in node and isinstance(node["enum"], list):
        result["enum"] = [str(item) for item in node["enum"] if item is not None]
    if "format" in node and node["format"] in {"date-time", "enum"}:
        result["format"] = node["format"]
    if "properties" in node and isinstance(node["properties"], dict):
        props = {str(k): _sanitize_schema(v) for k, v in node["properties"].items()}
        result["properties"] = props
        if isinstance(node.get("required"), list):
            req = [str(k) for k in node["required"] if str(k) in props]
            if req:
                result["required"] = req
    if "items" in node:
        result["items"] = _sanitize_schema(node["items"])
    if result.get("type") == "OBJECT" and "properties" not in result:
        result["properties"] = {}
    if "type" not in result:
        result["type"] = "OBJECT" if "properties" in result else "STRING"
    return {k: v for k, v in result.items() if k in _ALLOWED_SCHEMA_KEYS}


def _convert_tools(tools: list[dict]) -> list[dict]:
    declarations: list[dict] = []
    for item in tools:
        fn = item.get("function") or {}
        name = str(fn.get("name") or "").strip()
        if not name:
            continue
        decl: dict = {
            "name": name,
            "description": str(fn.get("description") or ""),
        }
        params = fn.get("parameters")
        if isinstance(params, dict) and params.get("properties"):
            decl["parameters"] = _sanitize_schema(params)
        declarations.append(decl)
    return [{"functionDeclarations": declarations}] if declarations else []


def _sort_key(model_id: str) -> tuple[int, str]:
    lower = model_id.lower()
    for idx, prefix in enumerate(_PRIORITY_PREFIXES):
        if lower.startswith(prefix):
            return (idx, lower)
    return (len(_PRIORITY_PREFIXES), lower)


class GeminiProvider:
    """Client for the Google Gemini REST API using x-goog-api-key header authentication."""

    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    def _headers(self, api_key: str | None) -> dict[str, str]:
        if not api_key:
            raise ProviderError("Add your Gemini API key in Settings to use Gemini models.")
        return {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        }

    async def models(self, api_key: str | None) -> list[ModelInfo]:
        headers = self._headers(api_key)
        with _provider_errors():
            response = await self.client.get(
                f"{GEMINI_BASE_URL}/models",
                params={"pageSize": 100},
                headers=headers,
                timeout=15,
            )
            if not response.is_success:
                raise ProviderError(_extract_error(response))
            raw_models = response.json().get("models") or []
            seen: set[str] = set()
            items: list[ModelInfo] = []
            for entry in raw_models:
                methods = entry.get("supportedGenerationMethods") or []
                if "generateContent" not in methods:
                    continue
                full_name = str(entry.get("name") or "")
                model_id = full_name.removeprefix("models/").strip()
                lower = model_id.lower()
                if not model_id or model_id in seen or any(tok in lower for tok in _EXCLUDED_TOKENS):
                    continue
                seen.add(model_id)
                items.append(ModelInfo(
                    name=model_id,
                    size=0,
                    parameters="Cloud",
                    family="gemini",
                    provider="gemini",
                    label=str(entry.get("displayName") or ""),
                ))
            items.sort(key=lambda m: _sort_key(m.name))
            return items

    def _build_payload(self, request: ChatRequest, tools: list[dict]) -> dict:
        contents = [
            {
                "role": "model" if message.role == "assistant" else "user",
                "parts": [{"text": message.content}],
            }
            for message in request.messages
        ]
        payload: dict = {
            "contents": contents,
            "generationConfig": {
                "temperature": request.options.temperature,
                "topP": request.options.top_p,
                "maxOutputTokens": request.options.num_predict,
            },
        }
        if request.system.strip():
            payload["systemInstruction"] = {"parts": [{"text": request.system}]}
        gemini_tools = _convert_tools(tools)
        if gemini_tools:
            payload["tools"] = gemini_tools
        return payload

    async def generate(
        self,
        request: ChatRequest,
        tools: list[dict],
        api_key: str | None = None,
    ) -> AsyncIterator[str | Usage | ToolCall]:
        headers = self._headers(api_key)
        payload = self._build_payload(request, tools)
        input_tokens: int | None = None
        output_tokens: int | None = None
        finish_reason = "stop"
        saw_chunk = False

        with _provider_errors():
            async with self.client.stream(
                "POST",
                f"{GEMINI_BASE_URL}/models/{request.model}:streamGenerateContent",
                params={"alt": "sse"},
                headers=headers,
                json=payload,
            ) as response:
                if not response.is_success:
                    await response.aread()
                    raise ProviderError(_extract_error(response))
                async for line in response.aiter_lines():
                    stripped = line.strip()
                    if not stripped or not stripped.startswith("data:"):
                        continue
                    data = stripped[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    chunk = json.loads(data)
                    saw_chunk = True
                    if chunk.get("error"):
                        err = chunk["error"]
                        msg = err.get("message") if isinstance(err, dict) else err
                        raise ProviderError(str(msg)[:400])
                    if meta := chunk.get("usageMetadata"):
                        if isinstance(meta.get("promptTokenCount"), int):
                            input_tokens = meta["promptTokenCount"]
                        if isinstance(meta.get("candidatesTokenCount"), int):
                            output_tokens = meta["candidatesTokenCount"]
                    candidates = chunk.get("candidates") or []
                    if not candidates:
                        continue
                    cand = candidates[0]
                    if cand.get("finishReason"):
                        finish_reason = str(cand["finishReason"]).lower()
                    parts = (cand.get("content") or {}).get("parts") or []
                    for part in parts:
                        if part.get("thought"):
                            continue
                        if tools and (fn := part.get("functionCall")):
                            name = str(fn.get("name") or "").strip()
                            args = fn.get("args") or {}
                            if name and isinstance(args, dict):
                                yield ToolCall(name, args)
                        text = part.get("text")
                        if isinstance(text, str) and text:
                            yield text

        if not saw_chunk:
            raise ProviderError("Gemini closed the stream before returning a response.")
        yield Usage(input_tokens, output_tokens, None, finish_reason)
