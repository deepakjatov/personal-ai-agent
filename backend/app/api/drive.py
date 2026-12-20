"""User-initiated Drive transfers, limited to this Orbit account and workspace."""
from contextlib import contextmanager
from io import BytesIO
from typing import Annotated
from urllib.parse import quote

from cryptography.fernet import InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from google.auth.exceptions import GoogleAuthError
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload
from starlette.concurrency import run_in_threadpool

from app.api.google import begin
from app.auth import User
from app.google_grants import GoogleGrant
from app.storage import valid_name

router = APIRouter(prefix="/api/drive", tags=["drive"])
MAX_BYTES = 5_000_000
FIELDS = "id,name,size,version,modifiedTime"
FileID = Annotated[str, Path(pattern=r"^[a-zA-Z0-9_-]{1,200}$")]


def connection(request: Request, user: User):
    return GoogleGrant(request.app.state.db, request.app.state.config, user, "drive")


Drive = Annotated[GoogleGrant, Depends(connection)]


@router.get("/status")
def status(grant: Drive):
    return grant.status()


@router.post("/connect")
def connect(request: Request, user: User):
    return begin(request, user, "drive")


@router.post("/disconnect")
def disconnect(grant: Drive):
    grant.disconnect()
    return {"configured": grant.config.configured, "connected": False}


@contextmanager
def drive_files(grant: GoogleGrant):
    try:
        credentials = grant.load()
        if not credentials:
            raise HTTPException(403, "Connect Google Drive in Integrations first.")
        with build("drive", "v3", credentials=credentials, cache_discovery=False) as client:
            yield client.files()
    except (GoogleAuthError, InvalidToken) as exc:
        raise HTTPException(403, "Reconnect Google Drive in Integrations.") from exc
    except HttpError as exc:
        if exc.resp.status == 404:
            raise HTTPException(404, "Drive file not found.") from exc
        if exc.resp.status == 403:
            raise HTTPException(403, "Check Google Drive permissions and enable the Drive API for this project.") from exc
        raise HTTPException(502, "Google Drive could not complete this request.") from exc
    except OSError as exc:
        raise HTTPException(502, "Could not reach Google Drive.") from exc


def properties(grant: GoogleGrant):
    return {"orbitUser": str(grant.user.user_id), "orbitWorkspace": str(grant.user.organization_id)}


def lookup(files, grant: GoogleGrant, file_id: str):
    item = files.get(fileId=file_id, fields=FIELDS + ",trashed,appProperties,mimeType").execute()
    tags = item.get("appProperties", {})
    if (item.get("trashed") or item["mimeType"].startswith("application/vnd.google-apps.")
            or any(tags.get(k) != v for k, v in properties(grant).items())):
        raise HTTPException(404, "Drive file not found.")
    return item


@router.get("/files")
def list_files(grant: Drive, page: str | None = Query(None, max_length=2048)):
    terms = ["trashed = false"]
    for key, value in properties(grant).items():
        terms.append(f"appProperties has {{ key='{key}' and value='{value}' }}")
    with drive_files(grant) as files:
        return files.list(q=" and ".join(terms), spaces="drive", pageSize=25, pageToken=page,
                          orderBy="modifiedTime desc", fields=f"nextPageToken,files({FIELDS})").execute()


def transfer(grant: GoogleGrant, data: bytes, name: str, file_id: str | None = None, version: str = ""):
    media = MediaIoBaseUpload(BytesIO(data), mimetype="application/octet-stream")
    with drive_files(grant) as files:
        if file_id:
            item = lookup(files, grant, file_id)
            if item["version"] != version:
                raise HTTPException(409, "This Drive file changed. Refresh before replacing it.")
            return files.update(fileId=file_id, media_body=media, fields=FIELDS).execute()
        return files.create(body={"name": name, "appProperties": properties(grant)},
                            media_body=media, fields=FIELDS).execute()


async def content(request: Request):
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "Send the file as application/octet-stream.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Drive transfers are limited to 5 MB.")
        data.extend(chunk)
    if not data:
        raise HTTPException(400, "Select a non-empty file.")
    return bytes(data)


@router.post("/files", status_code=201)
async def upload(name: str, request: Request, grant: Drive):
    if not valid_name(name):
        raise HTTPException(400, "Choose a plain filename without reserved characters.")
    return await run_in_threadpool(transfer, grant, await content(request), name)


@router.put("/files/{file_id}")
async def replace(file_id: FileID, version: str, request: Request, grant: Drive):
    return await run_in_threadpool(transfer, grant, await content(request), "", file_id, version)


@router.get("/files/{file_id}")
def download(file_id: FileID, grant: Drive):
    with drive_files(grant) as files:
        item = lookup(files, grant, file_id)
        if int(item.get("size", 0)) > MAX_BYTES:
            raise HTTPException(413, "Drive transfers are limited to 5 MB.")
        data = BytesIO()
        reader = MediaIoBaseDownload(data, files.get_media(fileId=file_id), chunksize=512 * 1024)
        done = False
        while not done:
            _, done = reader.next_chunk()
            if data.tell() > MAX_BYTES:
                raise HTTPException(413, "Drive transfers are limited to 5 MB.")
        filename = item["name"] if valid_name(item["name"]) else "download"
        return Response(data.getvalue(), media_type="application/octet-stream", headers={
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(filename, safe=""),
            "Content-Security-Policy": "default-src 'none'; sandbox",
        })
