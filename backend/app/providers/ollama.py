import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import contextmanager

import httpx

from app.providers import ProviderError, ToolCall, Usage
from app.schemas import ChatRequest, ModelInfo


@contextmanager
def provider_errors():
    try:
        yield
    except httpx.TimeoutException as exc:
        raise ProviderError("Ollama timed out. Try a smaller model or a shorter prompt.") from exc
    except httpx.HTTPStatusError as exc:
        raise ProviderError(f"Ollama returned HTTP {exc.response.status_code}. Check the connection and model.") from exc
    except httpx.RequestError as exc:
        raise ProviderError("Can't reach Ollama. Start ‘ollama serve’ and check the address in Settings.") from exc
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise ProviderError("Unexpected response. Check that the address points to an Ollama server.") from exc


class OllamaProvider:
    def __init__(
        self,
        client: httpx.AsyncClient,
        endpoints: tuple[str, ...] = ("http://127.0.0.1:11434",),
        allow_custom: bool = False,
    ):
        self.client = client
        self.endpoints = endpoints
        self.allow_custom = allow_custom
        self._capabilities: dict[tuple[str, str], list[str]] = {}
        self._tool_models: set[tuple[str, str]] = set()
        self._limit = asyncio.Semaphore(4)

    def _allowed(self, endpoint: str) -> bool:
        return endpoint in self.endpoints or (self.allow_custom and endpoint.startswith("https://"))

    async def _supports_chat(self, endpoint: str, model: dict) -> bool:
        name = model["name"]
        key = (endpoint, model.get("digest") or name)
        async with self._limit:
            if key not in self._capabilities:
                response = await self.client.post(
                    f"{endpoint}/api/show", json={"model": name}, timeout=15
                )
                caps = response.json().get("capabilities") if response.is_success else None
                if not caps:  # Older servers may omit capabilities.
                    return "embed" not in name.lower()
                self._capabilities[key] = caps
            caps = self._capabilities[key]
            if "tools" in caps:
                self._tool_models.add((endpoint, name))
            else:
                self._tool_models.discard((endpoint, name))
            return "completion" in caps

    async def models(self, endpoint: str) -> list[ModelInfo]:
        if not self._allowed(endpoint):
            raise ProviderError("Choose an Ollama address enabled by the server administrator.")
        with provider_errors():
            response = await self.client.get(f"{endpoint}/api/tags", timeout=6)
            response.raise_for_status()
            models = response.json()["models"]
            local = [m for m in models if not m.get("remote_host") and not m.get("remote_model")]
            supports_chat = await asyncio.gather(*(self._supports_chat(endpoint, m) for m in local))
            return [
                ModelInfo(
                    name=m["name"], size=m.get("size", 0),
                    parameters=m.get("details", {}).get("parameter_size", ""),
                    family=m.get("details", {}).get("family", ""),
                )
                for m, supported in zip(local, supports_chat) if supported
            ]

    async def generate(self, request: ChatRequest, tools: list[dict]) -> AsyncIterator[str | Usage | ToolCall]:
        if not self._allowed(request.endpoint):
            raise ProviderError("Choose an Ollama address enabled by the server administrator.")
        messages = [message.model_dump() for message in request.messages]
        if request.system.strip():
            messages.insert(0, {"role": "system", "content": request.system})
        payload = {
            "model": request.model,
            "messages": messages,
            "options": request.options.model_dump(exclude_none=True),
            "stream": True,
        }
        if tools and (request.endpoint, request.model) in self._tool_models:
            payload["tools"] = tools
        with provider_errors():
            async with self.client.stream("POST", f"{request.endpoint}/api/chat", json=payload) as response:
                if not response.is_success:
                    await response.aread()
                    if "application/json" in response.headers.get("content-type", ""):
                        error = response.json().get("error")
                        if error:
                            raise ProviderError(str(error)[:400])
                    response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    chunk = json.loads(line)
                    if chunk.get("error"):
                        raise ProviderError(str(chunk["error"])[:400])
                    message = chunk.get("message", {})
                    if payload.get("tools"):
                        for call in message.get("tool_calls") or []:
                            function = call["function"]
                            arguments = function.get("arguments", {})
                            if not isinstance(arguments, dict):
                                raise ProviderError("Invalid file search. Try /files followed by a filename.")
                            yield ToolCall(function["name"], arguments)
                    content = message.get("content")
                    if content:
                        if not isinstance(content, str):
                            raise ProviderError("Invalid message content from Ollama.")
                        yield content
                    if chunk.get("done"):
                        count, duration = chunk.get("eval_count"), chunk.get("eval_duration")
                        yield Usage(
                            input_tokens=chunk.get("prompt_eval_count"),
                            output_tokens=count,
                            tokens_per_second=round(count * 1e9 / duration, 1) if count and duration else None,
                            finish_reason=chunk.get("done_reason") or "stop",
                        )
                        return
        raise ProviderError("Ollama closed the stream before completing the response.")
