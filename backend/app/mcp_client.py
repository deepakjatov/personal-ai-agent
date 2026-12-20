"""Minimal Streamable HTTP MCP client (initialize -> tools/list -> tools/call)."""
import ipaddress
import json
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

PROTOCOL_VERSION = "2025-03-26"
CLIENT_INFO = {"name": "orbit", "version": "0.2.0"}
MAX_RESPONSE_BYTES = 512_000
MAX_RESULT_CHARS = 6000
MAX_TOOLS = 100
MAX_PAGES = 5
TIMEOUT_SECONDS = 15.0


class McpError(Exception):
    """Displayable MCP client error."""

    def __init__(self, status: int, detail: str):
        self.status = status
        self.detail = detail
        super().__init__(detail)


@dataclass(frozen=True)
class McpToolSpec:
    name: str
    description: str
    input_schema: dict

    def to_dict(self) -> dict:
        return {"name": self.name, "description": self.description, "inputSchema": self.input_schema}


def validate_mcp_url(raw: str) -> str:
    """Allow HTTPS remote MCP endpoints or HTTP loopback endpoints for local dev."""
    url = raw.strip()
    if not url or len(url) > 500:
        raise McpError(400, "Enter a valid MCP server URL.")
    parsed = urlsplit(url)
    if (
        not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
    ):
        raise McpError(400, "MCP URL must not contain credentials or fragments.")
    host = parsed.hostname.lower()
    is_loopback = host in {"127.0.0.1", "localhost", "::1"}
    if parsed.scheme == "http":
        if not is_loopback:
            raise McpError(400, "Remote MCP servers must use HTTPS. HTTP is only allowed on localhost/127.0.0.1.")
    elif parsed.scheme != "https":
        raise McpError(400, "MCP server URL must start with https:// (or http://127.0.0.1 for local servers).")
    if not is_loopback:
        try:
            addr = ipaddress.ip_address(host)
        except ValueError:
            addr = None
        if addr and (addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved or addr.is_multicast):
            raise McpError(400, "Remote MCP servers cannot target private or link-local IP addresses.")
    return url


def _parse_jsonrpc_body(content_type: str, raw: bytes, request_id: int) -> dict:
    if len(raw) > MAX_RESPONSE_BYTES:
        raise McpError(502, "MCP server response exceeded the 512 KB limit.")
    ctype = (content_type or "").lower()
    if "text/event-stream" in ctype:
        text = raw.decode("utf-8", errors="replace")
        last_message: dict | None = None
        for block in text.replace("\r\n", "\n").split("\n\n"):
            data_lines = [line[5:].lstrip() for line in block.split("\n") if line.startswith("data:")]
            if not data_lines:
                continue
            payload = "\n".join(data_lines).strip()
            if not payload:
                continue
            try:
                parsed = json.loads(payload)
            except ValueError:
                continue
            if isinstance(parsed, dict):
                last_message = parsed
                if parsed.get("id") == request_id:
                    return parsed
        if last_message is not None:
            return last_message
        raise McpError(502, "MCP server returned an empty event stream.")
    try:
        parsed = json.loads(raw)
    except ValueError as exc:
        raise McpError(502, "MCP server returned invalid JSON.") from exc
    if not isinstance(parsed, dict):
        raise McpError(502, "MCP server returned an unexpected JSON-RPC payload.")
    return parsed


def _format_tool_result(result: dict) -> tuple[str, bool]:
    is_error = bool(result.get("isError"))
    chunks: list[str] = []
    for item in result.get("content") or []:
        if not isinstance(item, dict):
            continue
        item_type = item.get("type")
        if item_type == "text" and isinstance(item.get("text"), str):
            chunks.append(item["text"])
        elif item_type == "resource" and isinstance(item.get("resource"), dict):
            res = item["resource"]
            text = res.get("text")
            if isinstance(text, str):
                chunks.append(text)
    if not chunks and result.get("structuredContent") is not None:
        chunks.append(json.dumps(result["structuredContent"], ensure_ascii=False, indent=2))
    text_out = "\n\n".join(c.strip() for c in chunks if c.strip()).strip()
    if not text_out:
        text_out = json.dumps(result, ensure_ascii=False)[:MAX_RESULT_CHARS]
    if len(text_out) > MAX_RESULT_CHARS:
        text_out = text_out[:MAX_RESULT_CHARS].rstrip() + "\n…(truncated)"
    return text_out, is_error


class McpClient:
    """Stateless-friendly Streamable HTTP client performing MCP handshake per operation."""

    def __init__(self, url: str, token: str | None = None, transport: httpx.AsyncBaseTransport | None = None):
        self.url = validate_mcp_url(url)
        self.token = token.strip() if token else None
        self.transport = transport

    def _headers(self, session_id: str | None = None) -> dict[str, str]:
        headers = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "MCP-Protocol-Version": PROTOCOL_VERSION,
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if session_id:
            headers["Mcp-Session-Id"] = session_id
        return headers

    async def _post(
        self,
        client: httpx.AsyncClient,
        payload: dict,
        session_id: str | None = None,
        expect_response: bool = True,
    ) -> tuple[dict | None, str | None]:
        try:
            async with client.stream("POST", self.url, json=payload, headers=self._headers(session_id)) as resp:
                if resp.status_code in (401, 403):
                    raise McpError(resp.status_code, "MCP server rejected authentication. Check your bearer token and permissions.")
                if resp.status_code == 404:
                    raise McpError(404, "MCP endpoint not found. Check the server URL.")
                if resp.status_code >= 400:
                    raise McpError(502, f"MCP server returned HTTP {resp.status_code}.")
                next_session = resp.headers.get("mcp-session-id") or session_id
                if not expect_response or resp.status_code in (202, 204):
                    return None, next_session
                buf = bytearray()
                async for chunk in resp.aiter_bytes():
                    buf.extend(chunk)
                    if len(buf) > MAX_RESPONSE_BYTES:
                        raise McpError(502, "MCP server response exceeded the 512 KB limit.")
                data = _parse_jsonrpc_body(resp.headers.get("content-type", ""), bytes(buf), payload["id"])
        except McpError:
            raise
        except httpx.TimeoutException as exc:
            raise McpError(504, "MCP server timed out.") from exc
        except httpx.RequestError as exc:
            raise McpError(502, "Could not reach the MCP server.") from exc

        if "error" in data and isinstance(data["error"], dict):
            msg = str(data["error"].get("message") or "MCP tool request failed.")[:240]
            raise McpError(502, msg)
        result = data.get("result")
        if not isinstance(result, dict):
            raise McpError(502, "MCP server response was missing a result object.")
        return result, next_session

    async def _handshake(self, client: httpx.AsyncClient) -> str | None:
        _, session_id = await self._post(
            client,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": CLIENT_INFO,
                },
            },
        )
        # Notify the server that initialization finished; some stateless servers return 202/204.
        try:
            await self._post(
                client,
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                session_id=session_id,
                expect_response=False,
            )
        except McpError:
            pass
        return session_id

    async def _close_session(self, client: httpx.AsyncClient, session_id: str | None) -> None:
        if not session_id:
            return
        try:
            await client.delete(self.url, headers=self._headers(session_id))
        except httpx.RequestError:
            pass

    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=httpx.Timeout(TIMEOUT_SECONDS, connect=5.0),
            follow_redirects=False,
            trust_env=False,
            transport=self.transport,
        )

    async def list_tools(self) -> list[McpToolSpec]:
        async with self._http() as client:
            session_id = await self._handshake(client)
            try:
                specs: list[McpToolSpec] = []
                cursor: str | None = None
                for page in range(MAX_PAGES):
                    params = {"cursor": cursor} if cursor else {}
                    result, session_id = await self._post(
                        client,
                        {"jsonrpc": "2.0", "id": 2 + page, "method": "tools/list", "params": params},
                        session_id=session_id,
                    )
                    assert result is not None
                    for raw in result.get("tools") or []:
                        if not isinstance(raw, dict):
                            continue
                        name = raw.get("name")
                        if not isinstance(name, str) or not name.strip():
                            continue
                        schema = raw.get("inputSchema")
                        if not isinstance(schema, dict) or schema.get("type") != "object":
                            schema = {"type": "object", "properties": {}}
                        specs.append(
                            McpToolSpec(
                                name=name.strip()[:120],
                                description=str(raw.get("description") or "").strip()[:400],
                                input_schema=schema,
                            )
                        )
                        if len(specs) >= MAX_TOOLS:
                            return specs
                    next_cursor = result.get("nextCursor")
                    if not isinstance(next_cursor, str) or not next_cursor:
                        break
                    cursor = next_cursor
                return specs
            finally:
                await self._close_session(client, session_id)

    async def call_tool(self, tool_name: str, arguments: dict) -> tuple[str, bool]:
        async with self._http() as client:
            session_id = await self._handshake(client)
            try:
                result, session_id = await self._post(
                    client,
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {"name": tool_name, "arguments": arguments},
                    },
                    session_id=session_id,
                )
                assert result is not None
                return _format_tool_result(result)
            finally:
                await self._close_session(client, session_id)
