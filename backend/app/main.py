from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import router
from app.providers.ollama import OllamaProvider


@asynccontextmanager
async def lifespan(app: FastAPI):
    timeout = httpx.Timeout(300, connect=5)
    async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
        app.state.provider = OllamaProvider(client)
        yield


app = FastAPI(title="Orbit API", version="0.1.0", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
app.include_router(router)

dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if (dist / "index.html").is_file():
    app.mount("/", StaticFiles(directory=dist, html=True), name="web")
