"""A read-only agent tool. The model may supply search terms, never a path or URL."""

import re

from starlette.concurrency import run_in_threadpool

from app.providers import ProviderError
from app.storage import LocalBucket, StoredFile
from app.tools.base import AgentTool, ToolContext

FIND_FILES = {
    "type": "function",
    "function": {
        "name": "find_files",
        "description": (
            "Search the user's uploaded files by filename and return download cards in the chat. "
            "Only call for requests to find, give, list or download the user's existing files. "
            "Do not call for general questions, code generation or reading file contents."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Filename, keywords or extension. Empty string lists all."},
            },
            "required": ["query"],
        },
    },
}


def direct_query(prompt: str) -> str | None:
    """Also support deterministic commands and common requests on models without tool calling."""
    prompt = prompt.strip()
    explicit = re.fullmatch(r"/files?(?:\s+(.*))?", prompt, re.IGNORECASE)
    if explicit:
        return (explicit[1] or "").strip()
    if "\n" in prompt or len(prompt) > 350:
        return None
    if re.search(r"(?i)\b(?:google\s+drive|gdrive)\b|\b(?:in|from|on)\s+(?:my\s+|the\s+)?drive\b", prompt):
        return None
    if re.fullmatch(
        r"(?i)(?:please )?(?:(?:can|could|would) you )?(?:list|show|give|send|what|which)"
        r"(?: me| are| do you have)?(?: all)?(?: my| the| available| uploaded| saved| stored| data)*"
        r" files?(?: (?:do i have|are there|are available|have i uploaded|in (?:my |the )?(?:bucket|data folder|orbit storage)))?[?.!]*",
        prompt,
    ):
        return ""
    # Preserve an explicitly requested filename, including spaces, without asking the model to spell it.
    match = re.fullmatch(
        r"(?i)(?:please )?(?:(?:can|could|would) you )?(?:give|send|show|get|fetch|find|download|share|retrieve|i need|i want)"
        r"(?: me)?(?: my| the| file| named| called)*\s+[\x22'“\x60]?(.+\.[\w]{1,12})[\x22'”\x60]?[?.!]*",
        prompt,
    )
    if match:
        return match[1]
    match = re.fullmatch(r"(?i)(?:find|search)(?: my| the)? files? (?:for |named |matching )?(.+?)[?.!]*", prompt)
    return match[1] if match else None


def find_files(bucket: LocalBucket, query: str) -> tuple[list[StoredFile], int]:
    files = bucket.files()
    term = query.strip().casefold()
    exact = [item for item in files if item.name.casefold() == term]
    if exact:
        return exact, len(exact)
    parts = re.findall(r"\w+", term.replace("_", " "))
    if term in {"", "*", "*.*", "all", "all files"}:
        matches = files
    elif not parts or "/" in term or "\\" in term:
        matches = []
    else:
        matches = [item for item in files if all(word in item.name.casefold() for word in parts)]
    return matches[:12], len(matches)


def file_reply(total: int, shown: int) -> str:
    if not total:
        return "No matching files in Orbit Storage. Open **Orbit Storage** to upload one or try another name."
    if total == 1:
        return "Here’s your file."
    if shown < total:
        return f"Showing the newest {shown} of {total} matching files. Open **Orbit Storage** to browse them all."
    return f"I found {total} files."


def _parse_arguments(arguments: dict) -> dict:
    query = arguments.get("query", "")
    if not isinstance(query, str) or len(query) > 350:
        raise ProviderError("Invalid search. Try /files followed by a filename.")
    return {"query": query}


def _match_direct(prompt: str) -> dict | None:
    query = direct_query(prompt)
    return None if query is None else {"query": query}


def _start_event(arguments: dict, direct: bool) -> dict:
    return {"type": "tool_start", "name": "find_files", "query": arguments["query"], "direct": direct}


async def _run(context: ToolContext, arguments: dict) -> tuple[dict, str]:
    files, total = await run_in_threadpool(find_files, context.bucket, arguments["query"])
    return (
        {"files": [item.model_dump() for item in files], "total": total},
        file_reply(total, len(files)),
    )


FILE_SEARCH_TOOL = AgentTool(
    name="find_files",
    schema=FIND_FILES,
    enabled=lambda request: request.file_tools,
    parse_arguments=_parse_arguments,
    start_event=_start_event,
    run=_run,
    match_direct=_match_direct,
)
