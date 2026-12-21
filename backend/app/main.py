from contextlib import asynccontextmanager, nullcontext
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import router
from app.database import Config, database, migrate
from app.notifications.worker import workers
from app.providers.router import MultiProvider


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db = database(app.state.config)
    timeout = httpx.Timeout(300, connect=5)
    try:
        migrate(app.state.db)
        async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
            app.state.provider = MultiProvider(
                client,
                app.state.config.ollama_endpoints,
                allow_custom_ollama=app.state.config.allow_custom_ollama,
            )
            config = app.state.config
            async with workers(app.state.db, config) if config.notifications.worker else nullcontext():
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
        if request.url.path == "/manifest.webmanifest":
            response.headers["Content-Type"] = "application/manifest+json"
        if request.url.path == "/sw.js":
            response.headers["Cache-Control"] = "no-cache"
            response.headers["Content-Security-Policy"] = "default-src 'self'"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    application.include_router(router)
    # Mount the Next.js export even if index.html is being rebuilt.
    if dist.is_dir():
        application.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return application


app = create_app()
