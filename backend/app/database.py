"""PostgreSQL connection pool, versioned migrations and server-only configuration."""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url

from app.notifications.config import NotificationConfig

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Config:
    database_url: str = field(repr=False)
    token_key: str = field(repr=False)
    client_id: str
    client_secret: str = field(repr=False)
    origin: str = "http://127.0.0.1:5173"
    data: Path = ROOT / "data" / "organizations"
    ollama_endpoints: tuple[str, ...] = ("http://127.0.0.1:11434",)
    notifications: NotificationConfig = field(default_factory=NotificationConfig)

    @property
    def callback(self):
        return self.origin + "/api/auth/google/callback"

    @property
    def secure(self):
        return self.origin.startswith("https://")

    @property
    def configured(self):
        return bool(self.client_id and self.client_secret)

    @classmethod
    def load(cls):
        env = {**dotenv_values(ROOT / "backend/.env"), **os.environ}
        if not env.get("DATABASE_URL"):
            env = {**dotenv_values(ROOT / ".local/database.env"), **env}
        origin = env.get("ORBIT_ORIGIN", cls.origin).rstrip("/")
        parsed = urlsplit(origin)
        if (not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment
                or parsed.path or not (parsed.scheme == "https" or
                    (parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"}))):
            raise RuntimeError("ORBIT_ORIGIN must be an HTTPS origin or HTTP on loopback.")
        client_id = env.get("GOOGLE_CLIENT_ID", "")
        secret = env.get("GOOGLE_CLIENT_SECRET", "")
        if not client_id and not secret and parsed.hostname in {"127.0.0.1", "localhost"}:
            files = list((ROOT / ".local").glob("client_secret_*.json"))
            if len(files) == 1:
                web = json.loads(files[0].read_text(encoding="utf-8")).get("web", {})
                client_id, secret = web.get("client_id", ""), web.get("client_secret", "")
        ports = tuple(dict.fromkeys(int(port) for port in env.get("ORBIT_OLLAMA_PORTS", "11434").split(",")))
        if not all(1 <= port <= 65535 for port in ports):
            raise RuntimeError("ORBIT_OLLAMA_PORTS requires a comma-separated list of valid ports.")
        return cls(env.get("DATABASE_URL", ""), env.get("ORBIT_TOKEN_KEY", ""), client_id, secret, origin,
                   ollama_endpoints=tuple(f"http://127.0.0.1:{port}" for port in ports),
                   notifications=NotificationConfig.load(env, origin, ROOT / ".local"))


def database(config: Config) -> Engine:
    if not config.database_url or not config.token_key:
        raise RuntimeError("Start with python dev.py or set DATABASE_URL and ORBIT_TOKEN_KEY in backend/.env.")
    Fernet(config.token_key)
    url = make_url(config.database_url)
    if url.get_backend_name() != "postgresql":
        raise RuntimeError("Orbit requires a PostgreSQL DATABASE_URL.")
    return create_engine(url.set(drivername="postgresql+psycopg"), pool_pre_ping=True,
                         hide_parameters=True, connect_args={"connect_timeout": 5})


def migrate(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(171602884)"))
        conn.execute(text("CREATE TABLE IF NOT EXISTS orbit_migrations (version text PRIMARY KEY)"))
        versions = set(conn.scalars(text("SELECT version FROM orbit_migrations")))
        for path in sorted(Path(__file__).parent.glob("schema_*.sql")):
            if path.stem not in versions:
                conn.exec_driver_sql(path.read_text(encoding="utf-8"))
                conn.execute(text("INSERT INTO orbit_migrations VALUES (:version)"), {"version": path.stem})
