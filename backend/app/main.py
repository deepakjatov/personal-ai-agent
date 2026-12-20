from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import router
from app.database import Config, database, migrate
from app.providers.ollama import OllamaProvider


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db = database(app.state.config)
    timeout = httpx.Timeout(300, connect=5)
    try:
        migrate(app.state.db)
        async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
            app.state.provider = OllamaProvider(client, app.state.config.ollama_endpoints)
            yield
    finally:
        app.state.db.dispose()


dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def create_app(config: Config | None = None):
    from urllib.parse import urlsplit
    application = FastAPI(title="Orbit API", version="0.2.0", lifespan=lifespan)
    application.state.config = config or Config.load()
    hostname = urlsplit(application.state.config.origin).hostname
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", hostname])

    @application.middleware("http")
    async def private_responses(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    application.include_router(router)
    # Vite temporarily removes index.html while rebuilding an existing dist.
    # Mount the directory so the completed build is picked up automatically.
    if dist.is_dir():
        application.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return application


app = create_app()
