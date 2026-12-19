"""HTTP routes for file library management."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from app.storage import LocalBucket, StorageError, StoredFile, get_bucket

router = APIRouter(prefix="/api/files", tags=["files"])
Bucket = Annotated[LocalBucket, Depends(get_bucket)]


@router.get("")
async def list_files(bucket: Bucket):
    try:
        items = await run_in_threadpool(bucket.files)
        return {"files": items, "max_bytes": bucket.limit}
    except (StorageError, OSError) as exc:
        raise HTTPException(503, "Cannot access the project data folder.") from exc


@router.put("", status_code=201, openapi_extra={"requestBody": {"required": True, "content": {
    "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
}}})
async def upload(name: str, request: Request, bucket: Bucket) -> StoredFile:
    """Upload one object as raw bytes. Existing names are never overwritten."""
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "Send the original file as application/octet-stream.")
    length = request.headers.get("content-length")
    if length and int(length) > bucket.limit:
        raise HTTPException(413, "File exceeds the upload limit.")
    try:
        return await bucket.upload(name, request.stream())
    except StorageError as exc:
        raise HTTPException(exc.status, exc.detail) from exc
    except OSError as exc:
        raise HTTPException(503, "Cannot save the file. Check folder permissions and free space.") from exc


@router.get("/download", response_class=FileResponse)
def download(name: str, bucket: Bucket, version: str | None = None):
    try:
        path = bucket.download(name, version)
    except StorageError as exc:
        raise HTTPException(exc.status, exc.detail) from exc
    except OSError as exc:
        raise HTTPException(503, "Cannot access the file.") from exc
    return FileResponse(path, filename=name, media_type="application/octet-stream",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
                                 "Content-Security-Policy": "default-src 'none'; sandbox"})
