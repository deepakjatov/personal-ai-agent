"""Streaming Chat Completions provider for OpenAI and Mistral APIs."""

import json
import re
from collections.abc import AsyncIterator
from contextlib import contextmanager
from typing import Literal

import httpx

from app.providers import ProviderError, ToolCall, Usage
from app.schemas import ChatRequest, ModelInfo

OpenAICompatId = Literal["openai", "mistral", "groq"]

PROVIDER_CONFIG: dict[OpenAICompatId, dict] = {
    "openai": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "exclude": (
            "embedding", "whisper", "tts", "dall-e", "gpt-image", "moderation",
            "realtime", "audio", "transcribe", "sora", "babbage", "davinci", "codex",
        ),
        "priority": ("gpt-5", "gpt-4.1", "gpt-4o", "o4-mini", "o3", "o1"),
    },
    "mistral": {
        "label": "Mistral",
        "base_url": "https://api.mistral.ai/v1",
        "exclude": ("embed", "moderation", "ocr"),
        "priority": ("mistral-large", "mistral-medium", "mistral-small", "magistral", "codestral", "ministral"),
    },
    "groq": {
        "label": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "exclude": ("whisper", "tts", "orpheus", "playai", "guard", "safeguard", "embed"),
        "priority": ("llama-3.3", "openai/gpt-oss", "llama-3.1", "qwen", "deepseek", "mixtral", "gemma"),
    },
}


def _is_reasoning_openai(model: str) -> bool:
    name = model.lower()
    return bool(re.match(r"^(?:o1|o3|o4|gpt-5)(?:$|-|\.)", name))


def _extract_error(response: httpx.Response, label: str) -> str:
    if response.status_code == 401:
        return f"{label} rejected the API key. Check your key in Settings."
    if response.status_code == 403:
        return f"{label} denied access. Check your API key permissions and billing."
    if response.status_code == 429:
        return f"{label} rate limit or quota exceeded. Try again shortly."
    if "application/json" in response.headers.get("content-type", ""):
        try:
            body = response.json()
        except ValueError:
            body = {}
        err = body.get("error")
        if isinstance(err, dict) and err.get("message"):
            return str(err["message"])[:400]
        if isinstance(err, str) and err:
            return err[:400]
        if body.get("message"):
            return str(body["message"])[:400]
    return f"{label} returned HTTP {response.status_code}. Check the API key and model."


@contextmanager
def _provider_errors(label: str):
    try:
        yield
    except httpx.TimeoutException as exc:
        raise ProviderError(f"{label} timed out. Try again or use a faster model.") from exc
    except httpx.HTTPStatusError as exc:
        raise ProviderError(_extract_error(exc.response, label)) from exc
    except httpx.RequestError as exc:
        raise ProviderError(f"Can't reach {label}. Check network connectivity and retry.") from exc
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise ProviderError(f"Unexpected response from {label}.") from exc


def _sort_key(model_id: str, priorities: tuple[str, ...]) -> tuple[int, str]:
    lower = model_id.lower()
    for idx, prefix in enumerate(priorities):
        if lower.startswith(prefix):
            return (idx, lower)
    return (len(priorities), lower)


class OpenAICompatProvider:
    """Client for OpenAI and Mistral REST APIs using pure httpx SSE streaming."""

    def __init__(self, client: httpx.AsyncClient, provider_id: OpenAICompatId):
        self.client = client
        self.provider_id = provider_id
        cfg = PROVIDER_CONFIG[provider_id]
        self.label: str = cfg["label"]
        self.base_url: str = cfg["base_url"]
        self.exclude: tuple[str, ...] = cfg["exclude"]
        self.priority: tuple[str, ...] = cfg["priority"]

    def _headers(self, api_key: str | None) -> dict[str, str]:
        if not api_key:
            raise ProviderError(f"Add your {self.label} API key in Settings to use {self.label} models.")
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

    def _include_model(self, model_id: str) -> bool:
        lower = model_id.lower()
        if any(token in lower for token in self.exclude):
            return False
        if self.provider_id == "openai":
            return lower.startswith(("gpt-", "o1", "o3", "o4", "chatgpt-"))
        return True

    async def models(self, api_key: str | None) -> list[ModelInfo]:
        headers = self._headers(api_key)
        with _provider_errors(self.label):
            response = await self.client.get(f"{self.base_url}/models", headers=headers, timeout=15)
            if not response.is_success:
                raise ProviderError(_extract_error(response, self.label))
            raw_models = response.json().get("data") or []
            seen: set[str] = set()
            items: list[ModelInfo] = []
            for entry in raw_models:
                model_id = str(entry.get("id") or "").strip()
                if not model_id or model_id in seen or not self._include_model(model_id):
                    continue
                seen.add(model_id)
                owner = str(entry.get("owned_by") or self.provider_id)
                items.append(ModelInfo(
                    name=model_id,
                    size=0,
                    parameters="Cloud",
                    family=owner,
                    provider=self.provider_id,
                ))
            items.sort(key=lambda m: _sort_key(m.name, self.priority))
            return items

    def _build_payload(self, request: ChatRequest, tools: list[dict]) -> dict:
        messages = [message.model_dump() for message in request.messages]
        if request.system.strip():
            messages.insert(0, {"role": "system", "content": request.system})
        payload: dict = {
            "model": request.model,
            "messages": messages,
            "stream": True,
        }
        opts = request.options
        if self.provider_id == "openai":
            if _is_reasoning_openai(request.model):
                payload["max_completion_tokens"] = opts.num_predict
            else:
                payload["max_tokens"] = opts.num_predict
                payload["temperature"] = opts.temperature
                payload["top_p"] = opts.top_p
                if opts.seed is not None:
                    payload["seed"] = opts.seed
            payload["stream_options"] = {"include_usage": True}
        else:
            payload["max_tokens"] = opts.num_predict
            payload["temperature"] = opts.temperature
            payload["top_p"] = opts.top_p
            if opts.seed is not None:
                payload["random_seed" if self.provider_id == "mistral" else "seed"] = opts.seed
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        return payload

    async def generate(
        self,
        request: ChatRequest,
        tools: list[dict],
        api_key: str | None = None,
    ) -> AsyncIterator[str | Usage | ToolCall]:
        headers = self._headers(api_key)
        payload = self._build_payload(request, tools)
        tool_buffers: dict[int, dict[str, str]] = {}
        finish_reason = "stop"
        input_tokens: int | None = None
        output_tokens: int | None = None
        saw_done = False

        with _provider_errors(self.label):
            async with self.client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
            ) as response:
                if not response.is_success:
                    await response.aread()
                    raise ProviderError(_extract_error(response, self.label))
                async for line in response.aiter_lines():
                    stripped = line.strip()
                    if not stripped or not stripped.startswith("data:"):
                        continue
                    data = stripped[5:].strip()
                    if data == "[DONE]":
                        saw_done = True
                        break
                    chunk = json.loads(data)
                    if chunk.get("error"):
                        err = chunk["error"]
                        msg = err.get("message") if isinstance(err, dict) else err
                        raise ProviderError(str(msg)[:400])
                    if usage := chunk.get("usage") or (chunk.get("x_groq") or {}).get("usage"):
                        if isinstance(usage.get("prompt_tokens"), int):
                            input_tokens = usage["prompt_tokens"]
                        if isinstance(usage.get("completion_tokens"), int):
                            output_tokens = usage["completion_tokens"]
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0]
                    if choice.get("finish_reason"):
                        finish_reason = str(choice["finish_reason"])
                    delta = choice.get("delta") or {}
                    if tools and delta.get("tool_calls"):
                        for item in delta["tool_calls"]:
                            idx = int(item.get("index", 0))
                            buf = tool_buffers.setdefault(idx, {"name": "", "arguments": ""})
                            fn = item.get("function") or {}
                            if fn.get("name"):
                                buf["name"] += str(fn["name"])
                            if fn.get("arguments"):
                                buf["arguments"] += str(fn["arguments"])
                    content = delta.get("content")
                    if isinstance(content, str) and content:
                        yield content
                    elif isinstance(content, list):
                        for part in content:
                            if isinstance(part, dict) and isinstance(part.get("text"), str) and part["text"]:
                                yield part["text"]

        if tool_buffers:
            for idx in sorted(tool_buffers):
                name = tool_buffers[idx]["name"].strip()
                raw_args = tool_buffers[idx]["arguments"].strip() or "{}"
                if not name:
                    continue
                try:
                    parsed = json.loads(raw_args)
                except ValueError as exc:
                    raise ProviderError(f"{self.label} returned invalid tool arguments.") from exc
                if not isinstance(parsed, dict):
                    raise ProviderError(f"{self.label} returned invalid tool arguments.")
                yield ToolCall(name, parsed)
            yield Usage(input_tokens, output_tokens, None, finish_reason)
            return

        if not saw_done and finish_reason == "stop" and input_tokens is None and output_tokens is None:
            raise ProviderError(f"{self.label} closed the stream before completing the response.")
        yield Usage(input_tokens, output_tokens, None, finish_reason)
