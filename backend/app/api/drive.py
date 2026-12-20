"""User-initiated Drive transfers, limited to this Orbit account and workspace."""
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from app.api.google import begin
from app.auth import User
from app.drive import AccountDrive, DriveError, MAX_BYTES, get_drive
from app.storage import valid_name

router = APIRouter(prefix="/api/drive", tags=["drive"])
FileID = Annotated[str, Path(pattern=r"^[a-zA-Z0-9_-]{1,200}$")]
Drive = Annotated[AccountDrive, Depends(get_drive)]


@router.get("/status")
def status(drive: Drive):
    return drive.status()


@router.post("/connect")
def connect(request: Request, user: User):
    return begin(request, user, "drive")


@router.post("/disconnect")
def disconnect(drive: Drive):
    return drive.disconnect()


@router.get("/files")
def list_files(drive: Drive, page: str | None = Query(None, max_length=2048)):
    try:
        return drive.list_files(page)
    except DriveError as exc:
        raise HTTPException(exc.status, exc.detail) from exc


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
async def upload(name: str, request: Request, drive: Drive):
    if not valid_name(name):
        raise HTTPException(400, "Choose a plain filename without reserved characters.")
    try:
        return await run_in_threadpool(drive.transfer, await content(request), name)
    except DriveError as exc:
        raise HTTPException(exc.status, exc.detail) from exc


@router.put("/files/{file_id}")
async def replace(file_id: FileID, version: str, request: Request, drive: Drive):
    try:
        return await run_in_threadpool(drive.transfer, await content(request), "", file_id, version)
    except DriveError as exc:
        raise HTTPException(exc.status, exc.detail) from exc


@router.get("/files/{file_id}")
def download(file_id: FileID, drive: Drive):
    try:
        item, data = drive.download(file_id)
    except DriveError as exc:
        raise HTTPException(exc.status, exc.detail) from exc
    filename = drive.safe_filename(item["name"])
    return Response(data, media_type="application/octet-stream", headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(filename, safe=""),
        "Content-Security-Policy": "default-src 'none'; sandbox",
    })
