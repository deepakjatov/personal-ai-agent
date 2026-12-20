"""Account-scoped Google Drive service using the drive.file grant."""
from contextlib import contextmanager
from io import BytesIO
import re

from cryptography.fernet import InvalidToken
from fastapi import Request
from google.auth.exceptions import GoogleAuthError
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

from app.auth import Principal, User
from app.google_grants import GoogleGrant
from app.storage import valid_name

MAX_BYTES = 5_000_000
MAX_TEXT_BYTES = 200_000
MAX_TEXT_CHARS = 6000
MAX_RESULTS_LIMIT = 12
SEARCH_SCAN_SIZE = 100
FIELDS = "id,name,size,version,modifiedTime"
FILE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,200}$")
TEXT_EXTENSIONS = {
    "txt", "md", "markdown", "csv", "tsv", "json", "yaml", "yml", "xml",
    "log", "ini", "cfg", "toml", "py", "js", "ts", "tsx", "jsx", "css",
    "html", "sql", "sh", "ps1", "rst", "tex",
}


class DriveError(Exception):
    """Displayable Google Drive integration failure."""

    def __init__(self, status: int, detail: str):
        self.status = status
        self.detail = detail
        super().__init__(detail)


class AccountDrive:
    """Drive wrapper strictly bound to one Orbit user, workspace and drive.file grant."""

    def __init__(self, db, config, user: Principal):
        self.grant = GoogleGrant(db, config, user, "drive")

    def properties(self) -> dict[str, str]:
        return {
            "orbitUser": str(self.grant.user.user_id),
            "orbitWorkspace": str(self.grant.user.organization_id),
        }

    def is_connected(self) -> bool:
        try:
            return self.grant.load() is not None
        except (GoogleAuthError, InvalidToken, ValueError):
            return False

    def status(self) -> dict:
        return self.grant.status()

    def disconnect(self) -> dict:
        self.grant.disconnect()
        return {"configured": self.grant.config.configured, "connected": False}

    @contextmanager
    def _files(self):
        try:
            credentials = self.grant.load()
            if not credentials:
                raise DriveError(403, "Connect Google Drive in Integrations first.")
            with build("drive", "v3", credentials=credentials, cache_discovery=False) as client:
                yield client.files()
        except DriveError:
            raise
        except (GoogleAuthError, InvalidToken, ValueError) as exc:
            raise DriveError(403, "Reconnect Google Drive in Integrations.") from exc
        except HttpError as exc:
            if exc.resp.status == 404:
                raise DriveError(404, "Drive file not found.") from exc
            if exc.resp.status == 403:
                raise DriveError(403, "Check Google Drive permissions and enable the Drive API for this project.") from exc
            raise DriveError(502, "Google Drive could not complete this request.") from exc
        except OSError as exc:
            raise DriveError(502, "Could not reach Google Drive.") from exc

    def _query(self) -> str:
        terms = ["trashed = false"]
        for key, value in self.properties().items():
            terms.append(f"appProperties has {{ key='{key}' and value='{value}' }}")
        return " and ".join(terms)

    def _lookup(self, files, file_id: str) -> dict:
        item = files.get(fileId=file_id, fields=FIELDS + ",trashed,appProperties,mimeType").execute()
        tags = item.get("appProperties", {})
        if (
            item.get("trashed")
            or item["mimeType"].startswith("application/vnd.google-apps.")
            or any(tags.get(k) != v for k, v in self.properties().items())
        ):
            raise DriveError(404, "Drive file not found.")
        return item

    def _read_media(self, files, file_id: str, max_bytes: int) -> bytes:
        data = BytesIO()
        reader = MediaIoBaseDownload(data, files.get_media(fileId=file_id), chunksize=512 * 1024)
        done = False
        while not done:
            _, done = reader.next_chunk()
            if data.tell() > max_bytes:
                raise DriveError(413, f"Drive transfers are limited to {max_bytes // 1_000_000 or max_bytes} {'MB' if max_bytes >= 1_000_000 else 'bytes'}.")
        return data.getvalue()

    def list_files(self, page: str | None = None, page_size: int = 25) -> dict:
        with self._files() as files:
            return files.list(
                q=self._query(),
                spaces="drive",
                pageSize=page_size,
                pageToken=page,
                orderBy="modifiedTime desc",
                fields=f"nextPageToken,files({FIELDS})",
            ).execute()

    def search_files(self, query: str = "", limit: int = MAX_RESULTS_LIMIT) -> tuple[list[dict], int]:
        safe_limit = max(1, min(limit, MAX_RESULTS_LIMIT))
        with self._files() as files:
            response = files.list(
                q=self._query(),
                spaces="drive",
                pageSize=SEARCH_SCAN_SIZE,
                orderBy="modifiedTime desc",
                fields=f"nextPageToken,files({FIELDS})",
            ).execute()
        items = response.get("files") or []
        term = query.strip().casefold()
        exact = [item for item in items if item.get("name", "").casefold() == term]
        if exact:
            return exact[:safe_limit], len(exact)
        parts = re.findall(r"\w+", term.replace("_", " "))
        if term in {"", "*", "*.*", "all", "all files"}:
            matches = items
        elif not parts or "/" in term or "\\" in term:
            matches = []
        else:
            matches = [item for item in items if all(word in item.get("name", "").casefold() for word in parts)]
        return matches[:safe_limit], len(matches)

    def transfer(self, data: bytes, name: str, file_id: str | None = None, version: str = "") -> dict:
        media = MediaIoBaseUpload(BytesIO(data), mimetype="application/octet-stream")
        with self._files() as files:
            if file_id:
                item = self._lookup(files, file_id)
                if item["version"] != version:
                    raise DriveError(409, "This Drive file changed. Refresh before replacing it.")
                return files.update(fileId=file_id, media_body=media, fields=FIELDS).execute()
            return files.create(
                body={"name": name, "appProperties": self.properties()},
                media_body=media,
                fields=FIELDS,
            ).execute()

    def download(self, file_id: str) -> tuple[dict, bytes]:
        with self._files() as files:
            item = self._lookup(files, file_id)
            if int(item.get("size", 0)) > MAX_BYTES:
                raise DriveError(413, "Drive transfers are limited to 5 MB.")
            content = self._read_media(files, file_id, MAX_BYTES)
            return item, content

    def read_text(self, file_id: str, max_chars: int = MAX_TEXT_CHARS) -> tuple[dict, str, bool]:
        if not FILE_ID_RE.fullmatch(file_id):
            raise DriveError(400, "Invalid Drive file ID.")
        with self._files() as files:
            item = self._lookup(files, file_id)
            size = int(item.get("size", 0))
            if size > MAX_TEXT_BYTES:
                raise DriveError(413, "This file is too large to read in chat (limit 200 KB). Download it instead.")
            ext = item.get("name", "").rsplit(".", 1)[-1].lower() if "." in item.get("name", "") else ""
            if ext and ext not in TEXT_EXTENSIONS:
                raise DriveError(415, "Only plain-text files can be read directly in chat. Download the file card instead.")
            raw = self._read_media(files, file_id, MAX_TEXT_BYTES)
        if b"\x00" in raw:
            raise DriveError(415, "This file looks binary and cannot be read as text in chat. Download it instead.")
        try:
            decoded = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DriveError(415, "This file is not UTF-8 text and cannot be read in chat. Download it instead.") from exc
        if len(decoded) > max_chars:
            return item, decoded[:max_chars].rstrip(), True
        return item, decoded, False

    @staticmethod
    def safe_filename(name: str) -> str:
        return name if valid_name(name) else "download"


def get_drive(request: Request, user: User) -> AccountDrive:
    return AccountDrive(request.app.state.db, request.app.state.config, user)
