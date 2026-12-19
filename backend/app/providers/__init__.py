from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol

from app.schemas import ChatRequest, ModelInfo


class ProviderError(Exception):
    """A short, displayable provider failure."""


@dataclass(frozen=True)
class Usage:
    input_tokens: int | None
    output_tokens: int | None
    tokens_per_second: float | None
    finish_reason: str


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict


class ChatProvider(Protocol):
    async def models(self, endpoint: str) -> list[ModelInfo]: ...
    def generate(self, request: ChatRequest, tools: list[dict]) -> AsyncIterator[str | Usage | ToolCall]: ...
