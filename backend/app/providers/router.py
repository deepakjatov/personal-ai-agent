"""Provider router dispatching requests across Ollama, OpenAI, Gemini, and Mistral."""

from collections.abc import AsyncIterator

import httpx

from app.providers import ProviderError, ToolCall, Usage
from app.providers.gemini import GeminiProvider
from app.providers.ollama import OllamaProvider
from app.providers.openai_compat import OpenAICompatProvider
from app.schemas import ChatRequest, ModelInfo, ProviderId


class BoundProvider:
    """Adapter binding a single request's provider and optional API key to the ChatProvider protocol."""

    def __init__(self, router: "MultiProvider", provider: ProviderId, api_key: str | None = None):
        self._router = router
        self._provider = provider
        self._api_key = api_key

    async def models(self, endpoint: str) -> list[ModelInfo]:
        return await self._router.models(endpoint, provider=self._provider, api_key=self._api_key)

    def generate(self, request: ChatRequest, tools: list[dict]) -> AsyncIterator[str | Usage | ToolCall]:
        return self._router.generate(request, tools, api_key=self._api_key)


class MultiProvider:
    """Aggregates Orbit's supported local and cloud LLM providers."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        ollama_endpoints: tuple[str, ...] = ("http://127.0.0.1:11434",),
        allow_custom_ollama: bool = False,
    ):
        self.ollama = OllamaProvider(client, ollama_endpoints, allow_custom=allow_custom_ollama)
        self.openai = OpenAICompatProvider(client, "openai")
        self.mistral = OpenAICompatProvider(client, "mistral")
        self.groq = OpenAICompatProvider(client, "groq")
        self.gemini = GeminiProvider(client)

    def bind(self, provider: ProviderId, api_key: str | None = None) -> BoundProvider:
        return BoundProvider(self, provider, api_key)

    async def models(
        self,
        endpoint: str,
        provider: ProviderId = "ollama",
        api_key: str | None = None,
    ) -> list[ModelInfo]:
        if provider == "ollama":
            return await self.ollama.models(endpoint)
        if provider == "openai":
            return await self.openai.models(api_key)
        if provider == "gemini":
            return await self.gemini.models(api_key)
        if provider == "mistral":
            return await self.mistral.models(api_key)
        if provider == "groq":
            return await self.groq.models(api_key)
        raise ProviderError(f"Unsupported provider: {provider}")

    def generate(
        self,
        request: ChatRequest,
        tools: list[dict],
        api_key: str | None = None,
    ) -> AsyncIterator[str | Usage | ToolCall]:
        if request.provider == "ollama":
            return self.ollama.generate(request, tools)
        if request.provider == "openai":
            return self.openai.generate(request, tools, api_key)
        if request.provider == "gemini":
            return self.gemini.generate(request, tools, api_key)
        if request.provider == "mistral":
            return self.mistral.generate(request, tools, api_key)
        if request.provider == "groq":
            return self.groq.generate(request, tools, api_key)
        raise ProviderError(f"Unsupported provider: {request.provider}")
