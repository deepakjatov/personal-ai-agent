"""Read-only Gmail search tool. Supports Gmail search syntax and direct /email commands."""

import re

from starlette.concurrency import run_in_threadpool

from app.gmail import EmailError
from app.providers import ProviderError
from app.tools.base import AgentTool, ToolContext

FIND_EMAILS = {
    "type": "function",
    "function": {
        "name": "find_emails",
        "description": (
            "Search the user's Gmail inbox (read-only) and return email summary cards in the chat. "
            "Use Gmail search syntax such as 'is:unread', 'from:alice', 'subject:invoice', or empty string for latest emails. "
            "Only call when the user asks to check, search, list, or find emails."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Gmail search query (e.g. 'is:unread', 'from:github', 'interview'). Empty string lists recent emails.",
                },
            },
            "required": ["query"],
        },
    },
}


def direct_email_query(prompt: str) -> str | None:
    """Support deterministic /email commands and clear natural requests on any model."""
    prompt = prompt.strip()
    explicit = re.fullmatch(r"/emails?(?:\s+(.*))?", prompt, re.IGNORECASE)
    if explicit:
        term = (explicit[1] or "").strip()
        if term.lower() in {"unread", "new"}:
            return "is:unread"
        return term
    if "\n" in prompt or len(prompt) > 300:
        return None
    if re.fullmatch(
        r"(?i)(?:please )?(?:(?:can|could|would) you )?(?:check|list|show|get|fetch|read|what are)"
        r"(?: me)?(?: my| the| latest| recent| new| unread)*"
        r" (?:e-?mails?|inbox|messages?)(?: (?:do i have|today|in (?:my )?gmail))?[?.!]*",
        prompt,
    ):
        return "is:unread" if re.search(r"(?i)\bunread\b|\bnew\b", prompt) else ""
    match = re.fullmatch(
        r"(?i)(?:please )?(?:find|search|check|show|get|list)(?: my| the)? (?:e-?mails?|gmail)(?: from| about| for| matching| with)? (.+?)[?.!]*",
        prompt,
    )
    return match[1].strip() if match else None


def email_reply(total: int, shown: int, query: str) -> str:
    if not total:
        if query:
            return f"No emails matched `{query}`."
        return "No emails found in your inbox."
    if shown == 1:
        return "Here’s the matching email. Click it to read the full message."
    if shown < total:
        return f"Showing the latest {shown} of approximately {total} matching emails. Click any card to read it."
    return f"I found {shown} emails. Click any card to read the full message."


def _parse_arguments(arguments: dict) -> dict:
    query = arguments.get("query", "")
    if not isinstance(query, str) or len(query) > 300:
        raise ProviderError("Invalid email search. Try /email followed by a search term.")
    return {"query": query}


def _match_direct(prompt: str) -> dict | None:
    query = direct_email_query(prompt)
    return None if query is None else {"query": query}


def _start_event(arguments: dict, direct: bool) -> dict:
    return {"type": "tool_start", "name": "find_emails", "query": arguments["query"], "direct": direct}


def _available(context: ToolContext) -> bool:
    return context.gmail is not None and context.gmail.is_connected()


async def _run(context: ToolContext, arguments: dict) -> tuple[dict, str]:
    if context.gmail is None or not context.gmail.is_connected():
        return (
            {"emails": [], "total": 0},
            "Gmail is not connected yet. Open **Settings → Gmail** to authorize read-only access.",
        )
    try:
        emails, total = await run_in_threadpool(context.gmail.search_messages, arguments["query"], 8)
    except EmailError as exc:
        raise ProviderError(exc.detail) from exc
    return (
        {"emails": [item.model_dump() for item in emails], "total": total},
        email_reply(total, len(emails), arguments["query"]),
    )


EMAIL_SEARCH_TOOL = AgentTool(
    name="find_emails",
    schema=FIND_EMAILS,
    enabled=lambda request: request.email_tools,
    parse_arguments=_parse_arguments,
    start_event=_start_event,
    run=_run,
    match_direct=_match_direct,
    available=_available,
)
