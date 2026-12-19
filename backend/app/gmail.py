"""Read-only Gmail API adapter using Desktop OAuth 2.0 credentials stored in .local/."""

import base64
import html
import json
import re
import threading
from pathlib import Path
from urllib.parse import urlparse

from pydantic import BaseModel

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
ROOT = Path(__file__).resolve().parents[2]
LOCAL_DIR = ROOT / ".local"
TOKEN_FILE = LOCAL_DIR / "gmail_token.json"
DEFAULT_WEB_REDIRECT_HOST = "127.0.0.1"
DEFAULT_WEB_REDIRECT_PORT = 8765
MAX_BODY_CHARS = 8000
MAX_RESULTS_LIMIT = 20
MESSAGE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,128}$")


def _oauth_redirect_config(creds_file: Path) -> tuple[str, int, bool]:
    """Return (host, port, trailing_slash) matching the client JSON type."""
    try:
        raw = json.loads(creds_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return DEFAULT_WEB_REDIRECT_HOST, 0, True
    if "installed" in raw:
        return DEFAULT_WEB_REDIRECT_HOST, 0, True
    web = raw.get("web") if isinstance(raw.get("web"), dict) else {}
    for uri in web.get("redirect_uris") or []:
        parsed = urlparse(uri)
        if parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"} and parsed.port:
            return parsed.hostname, parsed.port, parsed.path == "/"
    return DEFAULT_WEB_REDIRECT_HOST, DEFAULT_WEB_REDIRECT_PORT, True


class EmailError(Exception):
    """Displayable Gmail integration failure."""

    def __init__(self, status: int, detail: str):
        self.status = status
        self.detail = detail
        super().__init__(detail)


class EmailStatus(BaseModel):
    configured: bool
    connected: bool
    email: str | None = None
    credentials_file: str | None = None


class EmailSummary(BaseModel):
    id: str
    thread_id: str
    sender: str
    subject: str
    date: str
    snippet: str
    unread: bool


class EmailDetail(EmailSummary):
    to: str
    body: str
    truncated: bool


def _headers(payload: dict) -> dict[str, str]:
    result: dict[str, str] = {}
    for header in payload.get("headers") or []:
        name = header.get("name")
        value = header.get("value")
        if isinstance(name, str) and isinstance(value, str):
            result[name.lower()] = value
    return result


def _decode_part(data: str | None) -> str:
    if not data:
        return ""
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="replace")


def _strip_html(markup: str) -> str:
    cleaned = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", markup)
    cleaned = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</tr>", "\n", cleaned)
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    cleaned = html.unescape(cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _extract_body(payload: dict) -> tuple[str, bool]:
    plain_parts: list[str] = []
    html_parts: list[str] = []

    def walk(part: dict) -> None:
        mime = (part.get("mimeType") or "").lower()
        body_data = (part.get("body") or {}).get("data")
        if mime == "text/plain" and body_data:
            plain_parts.append(_decode_part(body_data))
        elif mime == "text/html" and body_data:
            html_parts.append(_decode_part(body_data))
        for child in part.get("parts") or []:
            walk(child)

    walk(payload)
    text = "\n\n".join(p.strip() for p in plain_parts if p.strip())
    if not text and html_parts:
        text = "\n\n".join(_strip_html(p) for p in html_parts if p.strip())
    text = text.strip()
    if len(text) > MAX_BODY_CHARS:
        return text[:MAX_BODY_CHARS].rstrip(), True
    return text, False


def _to_summary(message: dict) -> EmailSummary:
    headers = _headers(message.get("payload") or {})
    labels = set(message.get("labelIds") or [])
    return EmailSummary(
        id=message["id"],
        thread_id=message.get("threadId") or message["id"],
        sender=headers.get("from") or "Unknown sender",
        subject=headers.get("subject") or "(No subject)",
        date=headers.get("date") or "",
        snippet=html.unescape(message.get("snippet") or "").strip(),
        unread="UNREAD" in labels,
    )


class GmailService:
    """Thread-safe wrapper around the Gmail REST API (read-only scope)."""

    def __init__(self, local_dir: Path = LOCAL_DIR, token_file: Path | None = None):
        self.local_dir = local_dir
        self.token_file = token_file if token_file is not None else local_dir / "gmail_token.json"
        self._lock = threading.Lock()
        self._cached_email: str | None = None

    def credentials_path(self) -> Path | None:
        preferred = self.local_dir / "gmail_credentials.json"
        if preferred.is_file():
            return preferred
        if not self.local_dir.is_dir():
            return None
        matches = sorted(
            (p for p in self.local_dir.glob("client_secret_*.json") if p.is_file()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        return matches[0] if matches else None

    def _load_credentials(self):
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        if not self.token_file.is_file():
            return None
        creds = Credentials.from_authorized_user_file(str(self.token_file), SCOPES)
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            self._save_token(creds)
        if not creds or not creds.valid:
            return None
        return creds

    def _save_token(self, creds) -> None:
        self.local_dir.mkdir(parents=True, exist_ok=True)
        self.token_file.write_text(creds.to_json(), encoding="utf-8")

    def _build_client(self):
        from googleapiclient.discovery import build

        creds = self._load_credentials()
        if creds is None:
            raise EmailError(401, "Gmail is not connected yet. Open Settings → Gmail to connect.")
        return build("gmail", "v1", credentials=creds, cache_discovery=False)

    def is_connected(self) -> bool:
        try:
            with self._lock:
                return self._load_credentials() is not None
        except Exception:
            return False

    def status(self) -> EmailStatus:
        creds_file = self.credentials_path()
        connected = False
        email: str | None = None
        if self.token_file.is_file():
            try:
                with self._lock:
                    creds = self._load_credentials()
                    if creds is not None:
                        connected = True
                        if self._cached_email is None:
                            from googleapiclient.discovery import build

                            client = build("gmail", "v1", credentials=creds, cache_discovery=False)
                            profile = client.users().getProfile(userId="me").execute()
                            self._cached_email = profile.get("emailAddress")
                        email = self._cached_email
            except Exception:
                connected = False
                self._cached_email = None
        return EmailStatus(
            configured=creds_file is not None,
            connected=connected,
            email=email,
            credentials_file=creds_file.name if creds_file else None,
        )

    def connect(self) -> EmailStatus:
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build

        creds_file = self.credentials_path()
        if creds_file is None:
            raise EmailError(
                404,
                "No Google OAuth credentials JSON found in .local/. Download your Desktop app client secret there first.",
            )
        with self._lock:
            try:
                host, port, trailing_slash = _oauth_redirect_config(creds_file)
                flow = InstalledAppFlow.from_client_secrets_file(str(creds_file), SCOPES)
                creds = flow.run_local_server(
                    host=host,
                    port=port,
                    redirect_uri_trailing_slash=trailing_slash,
                    open_browser=True,
                    timeout_seconds=180,
                    prompt="consent",
                )
                self._save_token(creds)
                client = build("gmail", "v1", credentials=creds, cache_discovery=False)
                profile = client.users().getProfile(userId="me").execute()
                self._cached_email = profile.get("emailAddress")
            except EmailError:
                raise
            except Exception as exc:
                raise EmailError(502, f"Gmail authorization failed: {exc}") from exc
        return EmailStatus(
            configured=True,
            connected=True,
            email=self._cached_email,
            credentials_file=creds_file.name,
        )

    def disconnect(self) -> EmailStatus:
        with self._lock:
            self.token_file.unlink(missing_ok=True)
            self._cached_email = None
        creds_file = self.credentials_path()
        return EmailStatus(
            configured=creds_file is not None,
            connected=False,
            email=None,
            credentials_file=creds_file.name if creds_file else None,
        )

    def search_messages(self, query: str = "", limit: int = 8) -> tuple[list[EmailSummary], int]:
        safe_limit = max(1, min(limit, MAX_RESULTS_LIMIT))
        cleaned_query = query.strip()[:300]
        try:
            with self._lock:
                client = self._build_client()
                params: dict = {"userId": "me", "maxResults": safe_limit}
                if cleaned_query:
                    params["q"] = cleaned_query
                listed = client.users().messages().list(**params).execute()
                refs = listed.get("messages") or []
                total = int(listed.get("resultSizeEstimate") or len(refs))
                items: list[EmailSummary] = []
                for ref in refs:
                    msg = (
                        client.users()
                        .messages()
                        .get(
                            userId="me",
                            id=ref["id"],
                            format="metadata",
                            metadataHeaders=["From", "Subject", "Date"],
                        )
                        .execute()
                    )
                    items.append(_to_summary(msg))
                return items, max(total, len(items))
        except EmailError:
            raise
        except Exception as exc:
            raise EmailError(502, f"Could not search Gmail: {exc}") from exc

    def get_message(self, message_id: str) -> EmailDetail:
        if not MESSAGE_ID_RE.fullmatch(message_id):
            raise EmailError(400, "Invalid email message ID.")
        try:
            with self._lock:
                client = self._build_client()
                message = client.users().messages().get(userId="me", id=message_id, format="full").execute()
            payload = message.get("payload") or {}
            headers = _headers(payload)
            summary = _to_summary(message)
            body, truncated = _extract_body(payload)
            return EmailDetail(
                **summary.model_dump(),
                to=headers.get("to") or "",
                body=body or summary.snippet,
                truncated=truncated,
            )
        except EmailError:
            raise
        except Exception as exc:
            raise EmailError(502, f"Could not read that email: {exc}") from exc


gmail = GmailService()


def get_gmail() -> GmailService:
    return gmail


if __name__ == "__main__":
    result = gmail.connect()
    print(f"Connected Gmail: {result.email}")
