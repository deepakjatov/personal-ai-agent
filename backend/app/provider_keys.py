"""Encrypted per-user, per-workspace API key storage for cloud LLM providers."""

import os
from typing import Literal

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.auth import Principal, User, audit
from app.database import Config

CloudProviderId = Literal["openai", "gemini", "mistral", "groq"]
CLOUD_PROVIDERS: tuple[CloudProviderId, ...] = ("openai", "gemini", "mistral", "groq")

ENV_KEYS: dict[CloudProviderId, str] = {
    "openai": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "mistral": "MISTRAL_API_KEY",
    "groq": "GROQ_API_KEY",
}

PROVIDER_LABELS: dict[str, str] = {
    "ollama": "Ollama",
    "openai": "OpenAI",
    "gemini": "Gemini",
    "mistral": "Mistral",
    "groq": "Groq",
}


def mask_key(api_key: str) -> str:
    """Return a non-sensitive preview hint without revealing the secret."""
    cleaned = api_key.strip()
    if len(cleaned) <= 8:
        return "••••"
    return f"{cleaned[:3]}…{cleaned[-4:]}"


def validate_api_key(provider: str, raw: str) -> str:
    if provider not in CLOUD_PROVIDERS:
        raise HTTPException(404, "Unsupported provider.")
    cleaned = (raw or "").strip()
    if len(cleaned) < 12 or len(cleaned) > 512 or any(ch.isspace() for ch in cleaned):
        raise HTTPException(400, f"Enter a valid {PROVIDER_LABELS[provider]} API key (no spaces).")
    return cleaned


class ProviderKeyStore:
    """Stores Fernet-encrypted API keys scoped to (organization_id, user_id, provider)."""

    def __init__(self, db: Engine, config: Config, user: Principal):
        self.db = db
        self.config = config
        self.user = user
        self.cipher = Fernet(config.token_key)

    def _decrypt(self, raw: bytes) -> str | None:
        try:
            return self.cipher.decrypt(bytes(raw)).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError):
            return None

    def _env_key(self, provider: CloudProviderId) -> str | None:
        value = os.getenv(ENV_KEYS[provider], "").strip()
        return value or None

    def status(self) -> list[dict]:
        with self.db.connect() as conn:
            rows = conn.execute(text("""
                SELECT provider, encrypted_key, updated_at
                FROM provider_keys
                WHERE organization_id=:org AND user_id=:user
            """), self.user.scope).all()
        by_provider = {row.provider: row for row in rows}
        items: list[dict] = []
        for provider in CLOUD_PROVIDERS:
            row = by_provider.get(provider)
            if row is not None:
                decrypted = self._decrypt(row.encrypted_key)
                if decrypted:
                    items.append({
                        "provider": provider,
                        "label": PROVIDER_LABELS[provider],
                        "configured": True,
                        "source": "workspace",
                        "hint": mask_key(decrypted),
                        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
                    })
                    continue
            env_key = self._env_key(provider)
            if env_key:
                items.append({
                    "provider": provider,
                    "label": PROVIDER_LABELS[provider],
                    "configured": True,
                    "source": "server",
                    "hint": mask_key(env_key),
                    "updated_at": None,
                })
            else:
                items.append({
                    "provider": provider,
                    "label": PROVIDER_LABELS[provider],
                    "configured": False,
                    "source": None,
                    "hint": None,
                    "updated_at": None,
                })
        return items

    def save(self, provider: CloudProviderId, raw_key: str) -> dict:
        cleaned = validate_api_key(provider, raw_key)
        encrypted = self.cipher.encrypt(cleaned.encode("utf-8"))
        with self.db.begin() as conn:
            row = conn.execute(text("""
                INSERT INTO provider_keys (user_id, organization_id, provider, encrypted_key, updated_at)
                VALUES (:user, :org, :provider, :key, now())
                ON CONFLICT (organization_id, user_id, provider)
                DO UPDATE SET encrypted_key=EXCLUDED.encrypted_key, updated_at=now()
                RETURNING updated_at
            """), {**self.user.scope, "provider": provider, "key": encrypted}).first()
            audit(conn, "provider_key_saved", self.user.user_id, self.user.organization_id)
        return {
            "provider": provider,
            "label": PROVIDER_LABELS[provider],
            "configured": True,
            "source": "workspace",
            "hint": mask_key(cleaned),
            "updated_at": row.updated_at.isoformat() if row and row.updated_at else None,
        }

    def delete(self, provider: CloudProviderId) -> dict:
        if provider not in CLOUD_PROVIDERS:
            raise HTTPException(404, "Unsupported provider.")
        with self.db.begin() as conn:
            conn.execute(text("""
                DELETE FROM provider_keys
                WHERE organization_id=:org AND user_id=:user AND provider=:provider
            """), {**self.user.scope, "provider": provider})
            audit(conn, "provider_key_removed", self.user.user_id, self.user.organization_id)
        env_key = self._env_key(provider)
        return {
            "provider": provider,
            "label": PROVIDER_LABELS[provider],
            "configured": bool(env_key),
            "source": "server" if env_key else None,
            "hint": mask_key(env_key) if env_key else None,
            "updated_at": None,
        }

    def resolve(self, provider: CloudProviderId) -> str | None:
        with self.db.connect() as conn:
            raw = conn.scalar(text("""
                SELECT encrypted_key FROM provider_keys
                WHERE organization_id=:org AND user_id=:user AND provider=:provider
            """), {**self.user.scope, "provider": provider})
        if raw is not None:
            decrypted = self._decrypt(raw)
            if decrypted:
                return decrypted
        return self._env_key(provider)


def get_provider_keys(request: Request, user: User) -> ProviderKeyStore:
    return ProviderKeyStore(request.app.state.db, request.app.state.config, user)
