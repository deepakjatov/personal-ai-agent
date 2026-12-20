"""Shared interfaces and registry for modular Orbit agent tools."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.drive import AccountDrive
from app.gmail import GmailService
from app.schemas import ChatRequest
from app.storage import LocalBucket


@dataclass(frozen=True)
class ToolContext:
    """Runtime dependencies supplied to tool handlers."""

    bucket: LocalBucket
    gmail: GmailService | None = None
    drive: AccountDrive | None = None


@dataclass(frozen=True)
class ToolOutput:
    """Structured result emitted by a tool, with optional LLM synthesis follow-up."""

    fields: dict
    reply: str
    synthesize_system: str | None = None
    synthesize_prompt: str | None = None


@dataclass(frozen=True)
class AgentTool:
    """Contract implemented by every tool available to the agent runner."""

    name: str
    schema: dict
    enabled: Callable[[ChatRequest], bool]
    parse_arguments: Callable[[dict], dict]
    start_event: Callable[[dict, bool], dict]
    run: Callable[[ToolContext, dict], Awaitable[ToolOutput | tuple[dict, str]]]
    match_direct: Callable[[str], dict | None] | None = None
    available: Callable[[ToolContext], bool] | None = None


class ToolRegistry:
    """Registry that exposes enabled tool schemas, direct matchers, and handlers."""

    def __init__(self, tools: list[AgentTool] | None = None):
        self._tools: dict[str, AgentTool] = {}
        for tool in tools or []:
            self.register(tool)

    def register(self, tool: AgentTool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Duplicate tool registration: {tool.name}")
        self._tools[tool.name] = tool

    def names(self) -> list[str]:
        return list(self._tools)

    def tools(self) -> list[AgentTool]:
        return list(self._tools.values())

    def get(self, name: str, request: ChatRequest) -> AgentTool | None:
        tool = self._tools.get(name)
        if tool and tool.enabled(request):
            return tool
        return None

    def schemas(self, request: ChatRequest, context: ToolContext | None = None) -> list[dict]:
        return [
            tool.schema
            for tool in self._tools.values()
            if tool.enabled(request) and (context is None or tool.available is None or tool.available(context))
        ]

    def match_direct(self, prompt: str, request: ChatRequest) -> tuple[AgentTool, dict] | None:
        for tool in self._tools.values():
            if tool.match_direct and tool.enabled(request):
                arguments = tool.match_direct(prompt)
                if arguments is not None:
                    return tool, arguments
        return None
