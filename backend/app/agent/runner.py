"""Turn orchestration for Orbit. Future LangGraph loops can replace or wrap run_chat."""

from collections.abc import AsyncIterator
from dataclasses import asdict
from time import perf_counter
from uuid import uuid4

from starlette.concurrency import run_in_threadpool

from app.drive import AccountDrive
from app.gmail import GmailService
from app.mcp_store import McpStore
from app.providers import ChatProvider, ProviderError, ToolCall, Usage
from app.schemas import ChatRequest, Message
from app.storage import LocalBucket, StorageError
from app.tools import TOOLS, AgentTool, ToolContext, ToolOutput, ToolRegistry


async def run_chat(
    request: ChatRequest,
    provider: ChatProvider,
    bucket: LocalBucket,
    gmail: GmailService | None = None,
    drive: AccountDrive | None = None,
    mcp: McpStore | None = None,
    registry: ToolRegistry = TOOLS,
) -> AsyncIterator[dict]:
    """Generate provider-independent events for one conversation turn."""
    start = perf_counter()

    def elapsed() -> int:
        return round((perf_counter() - start) * 1000)

    yield {"type": "accepted", "run_id": uuid4().hex, "elapsed_ms": elapsed()}
    first_token = None
    context = ToolContext(bucket=bucket, gmail=gmail, drive=drive)
    active_registry = registry
    if request.mcp_tools and mcp is not None:
        mcp_tools = await run_in_threadpool(mcp.agent_tools)
        if mcp_tools:
            active_registry = ToolRegistry([*(registry.tools()), *mcp_tools])
    try:
        prompt = request.messages[-1].content
        direct_match = active_registry.match_direct(prompt, request)
        selected: tuple[AgentTool, dict] | None = direct_match
        direct = direct_match is not None
        usage = Usage(None, None, None, "tool")
        if not direct:
            yield {"type": "generating", "elapsed_ms": elapsed()}
            tool_schemas = await run_in_threadpool(active_registry.schemas, request, context)
            call_request = request
            if any(schema.get("function", {}).get("name") == "draft_email" for schema in tool_schemas):
                recent = " ".join(m.content for m in request.messages[-4:]).lower()
                if any(word in recent for word in ("email", "gmail", "draft", "send", "reply", "mail")):
                    hint = (
                        "You have the draft_email tool, which opens an editable card in the UI where the user "
                        "can Save Draft or click Confirm & Send via Gmail. Whenever the user asks to draft, compose, "
                        "write, reply to, or send an email (including follow-ups like 'send it'), call draft_email "
                        "with the full to, subject, and body instead of saying you cannot send emails. "
                        "Never claim an email was already sent."
                    )
                    call_request = request.model_copy(
                        update={"system": f"{request.system.strip()}\n\n{hint}".strip()}
                    )
            async for output in provider.generate(call_request, tool_schemas):
                if isinstance(output, Usage):
                    usage = output
                    break
                if isinstance(output, ToolCall):
                    tool = active_registry.get(output.name, request)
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

        if selected is not None:
            tool, arguments = selected
            yield {**tool.start_event(arguments, direct), "elapsed_ms": elapsed()}
            outcome = await tool.run(context, arguments)
            if isinstance(outcome, ToolOutput):
                result_fields, reply = outcome.fields, outcome.reply
                synth_system, synth_prompt = outcome.synthesize_system, outcome.synthesize_prompt
            else:
                result_fields, reply = outcome
                synth_system, synth_prompt = None, None
            yield {"type": "tool_result", **result_fields, "elapsed_ms": elapsed()}
            if synth_prompt:
                yield {"type": "generating", "elapsed_ms": elapsed()}
                synthesis_request = ChatRequest(
                    provider=request.provider,
                    endpoint=request.endpoint,
                    model=request.model,
                    system=synth_system or request.system,
                    messages=[Message(role="user", content=synth_prompt)],
                    options=request.options,
                    file_tools=False,
                    email_tools=False,
                    drive_tools=False,
                    mcp_tools=False,
                )
                async for output in provider.generate(synthesis_request, []):
                    if isinstance(output, Usage):
                        usage = output
                        break
                    if isinstance(output, str):
                        if first_token is None:
                            first_token = elapsed()
                        yield {"type": "delta", "content": output, "elapsed_ms": elapsed()}
                else:
                    raise ProviderError("The model stopped unexpectedly.")
            else:
                first_token = elapsed()
                yield {"type": "delta", "content": reply, "elapsed_ms": elapsed()}

        if first_token is None:
            raise ProviderError("No answer returned. Try increasing the output limit or changing models.")
        yield {"type": "done", "elapsed_ms": elapsed(), "first_token_ms": first_token, **asdict(usage)}
    except (StorageError, OSError):
        yield {"type": "error", "message": "Cannot access the data folder.", "elapsed_ms": elapsed()}
    except ProviderError as exc:
        yield {"type": "error", "message": str(exc), "elapsed_ms": elapsed()}
