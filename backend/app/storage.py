"""Flat, local object storage. Only regular files immediately under data/ are visible."""

import os
import re
import stat
from collections.abc import AsyncIterable
from pathlib import Path
from uuid import uuid4

import anyio
from fastapi import Request
from pydantic import BaseModel
from app.auth import User


class StoredFile(BaseModel):
    name: str
    size: int
    modified: int  # Unix milliseconds for the web UI
    version: str


class StorageError(Exception):
    def __init__(self, status: int, detail: str):
        self.status = status
        self.detail = detail
        super().__init__(detail)


def valid_name(name: str) -> bool:
    # Use the same flat key policy on Windows and POSIX, including device names and NTFS streams.
    return bool(
        0 < len(name) <= 200
        and len(name.encode("utf-8")) <= 255
        and not name.startswith((".", " "))
        and not name.endswith((".", " "))
        and not re.search(r'[\x00-\x1f\x7f<>:"/\\|?*\u202a-\u202e\u2066-\u2069]', name)
        and not re.fullmatch(r"(?i:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³])",
                             name.split(".")[0].rstrip())
    )


def is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


class LocalBucket:
    def __init__(self, root: Path, limit: int = 100 * 1024 * 1024):
        self.root = root
        self.limit = limit

    def prepare(self) -> None:
        self.root.mkdir(exist_ok=True)
        info = self.root.lstat()
        if is_link(info) or not stat.S_ISDIR(info.st_mode):
            raise StorageError(503, "The data folder must be a regular directory.")

    def _path(self, name: str) -> Path:
        if not valid_name(name):
            raise StorageError(400, "Use a plain filename without paths, reserved characters or a leading dot.")
        return self.root / name

    @staticmethod
    def _info(path: Path) -> StoredFile:
        try:
            info = path.lstat()
        except FileNotFoundError as exc:
            raise StorageError(404, "File not found in the data folder.") from exc
        if is_link(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise StorageError(404, "File not found in the data folder.")
        return StoredFile(name=path.name, size=info.st_size, modified=info.st_mtime_ns // 1_000_000,
                          version=f"{info.st_mtime_ns:x}-{info.st_size:x}-{info.st_ino:x}")

    def files(self) -> list[StoredFile]:
        self.prepare()
        items = []
        for entry in self.root.iterdir():
            if valid_name(entry.name):
                try:
                    items.append(self._info(entry))
                except (StorageError, FileNotFoundError, PermissionError):
                    continue
        return sorted(items, key=lambda item: (-item.modified, item.name.casefold()))

    def download(self, name: str, version: str | None) -> Path:
        self.prepare()
        path = self._path(name)
        info = self._info(path)
        if version and version != info.version:
            raise StorageError(409, "This file changed. Refresh Files and request the latest version.")
        return path

    async def upload(self, name: str, chunks: AsyncIterable[bytes]) -> StoredFile:
        self.prepare()
        dest = self._path(name)
        conflict = StorageError(409, "That name is already in use. Rename the file and try again.")
        if os.path.lexists(dest):
            raise conflict
        scratch = self.root / f".upload-{uuid4().hex}"
        size = 0
        try:
            async with await anyio.open_file(scratch, "xb") as handle:
                async for chunk in chunks:
                    size += len(chunk)
                    if size > self.limit:
                        raise StorageError(413, "File exceeds the upload limit.")
                    await handle.write(chunk)
            # Publish only complete uploads. Neither operation replaces existing files.
            if os.name == "nt":
                scratch.rename(dest)
            else:
                os.link(scratch, dest)
                scratch.unlink()
            return self._info(dest)
        except FileExistsError as exc:
            raise conflict from exc
        finally:
            scratch.unlink(missing_ok=True)


def get_bucket(request: Request, user: User) -> LocalBucket:
    base = request.app.state.config.data
    base.mkdir(exist_ok=True, parents=True)
    if is_link(base.lstat()) or is_link(base.parent.lstat()):
        raise StorageError(503, "Invalid storage directory.")
    return LocalBucket(base / str(user.organization_id))
