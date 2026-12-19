"""Turn orchestration for Orbit. Future LangGraph loops can replace or wrap run_chat."""

from collections.abc import AsyncIterator
from dataclasses import asdict
from time import perf_counter
from uuid import uuid4

from app.gmail import GmailService
from app.providers import ChatProvider, ProviderError, ToolCall, Usage
from app.schemas import ChatRequest
from app.storage import LocalBucket, StorageError
from app.tools import TOOLS, AgentTool, ToolContext, ToolRegistry


async def run_chat(
    request: ChatRequest,
    provider: ChatProvider,
    bucket: LocalBucket,
    gmail: GmailService | None = None,
    registry: ToolRegistry = TOOLS,
) -> AsyncIterator[dict]:
    """Generate provider-independent events for one conversation turn."""
    start = perf_counter()

    def elapsed() -> int:
        return round((perf_counter() - start) * 1000)

    yield {"type": "accepted", "run_id": uuid4().hex, "elapsed_ms": elapsed()}
    first_token = None
    context = ToolContext(bucket=bucket, gmail=gmail)
    try:
        prompt = request.messages[-1].content
        direct_match = registry.match_direct(prompt, request)
        selected: tuple[AgentTool, dict] | None = direct_match
        direct = direct_match is not None
        usage = Usage(None, None, None, "tool")
        if not direct:
            yield {"type": "generating", "elapsed_ms": elapsed()}
            tool_schemas = registry.schemas(request, context)
            async for output in provider.generate(request, tool_schemas):
                if isinstance(output, Usage):
                    usage = output
                    break
                if isinstance(output, ToolCall):
                    tool = registry.get(output.name, request)
                    if tool is None:
                        raise ProviderError("That tool is not available.")
                    if selected is None:
                        selected = (tool, tool.parse_arguments(output.arguments))
                elif selected is None:
                    if first_token is None:
                        first_token = elapsed()
                    yield {"type": "delta", "content": output, "elapsed_ms": elapsed()}
            else:
                raise ProviderError("The model stopped unexpectedly.")

        # Tool executions are terminal in this single-turn runner; only handlers create UI cards.
        if selected is not None:
            tool, arguments = selected
            yield {**tool.start_event(arguments, direct), "elapsed_ms": elapsed()}
            result_fields, reply = await tool.run(context, arguments)
            yield {"type": "tool_result", **result_fields, "elapsed_ms": elapsed()}
            first_token = elapsed()
            yield {"type": "delta", "content": reply, "elapsed_ms": elapsed()}

        if first_token is None:
            raise ProviderError("No answer returned. Try increasing the output limit or changing models.")
        yield {"type": "done", "elapsed_ms": elapsed(), "first_token_ms": first_token, **asdict(usage)}
    except (StorageError, OSError):
        yield {"type": "error", "message": "Cannot access the data folder.", "elapsed_ms": elapsed()}
    except ProviderError as exc:
        yield {"type": "error", "message": str(exc), "elapsed_ms": elapsed()}
