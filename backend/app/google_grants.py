"""Independent Google grants scoped to a user, workspace and service."""
import json
from datetime import datetime, timezone
from typing import Literal

from cryptography.fernet import Fernet, InvalidToken
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.auth import MembershipScope, audit
from app.database import Config
from app.gmail import READ_SCOPE, SCOPES, _has_compose_scope

TOKEN = "https://oauth2.googleapis.com/token"
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"
DRIVE_READONLY_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
Service = Literal["gmail", "drive"]
PERMISSIONS = {"gmail": SCOPES, "drive": [DRIVE_SCOPE, DRIVE_READONLY_SCOPE]}
REQUIRED = {"gmail": READ_SCOPE, "drive": DRIVE_SCOPE}


def has_drive_readonly(credentials: Credentials | None) -> bool:
    granted = set(getattr(credentials, "scopes", None) or [])
    return DRIVE_READONLY_SCOPE in granted or "https://www.googleapis.com/auth/drive" in granted


class GoogleGrant:
    def __init__(self, db: Engine, config: Config, user: MembershipScope, service: Service):
        self.db, self.config, self.user, self.service = db, config, user, service
        self.params = {**user.scope, "service": service}
        self.cipher = Fernet(config.token_key)

    def store(self, conn: Connection, token: dict) -> None:
        granted = token.get("scope", "").split()
        if REQUIRED[self.service] not in granted or not token.get("refresh_token"):
            raise ValueError("Required Google permission missing.")
        credentials = Credentials(
            token=token["access_token"], refresh_token=token["refresh_token"], token_uri=TOKEN,
            client_id=self.config.client_id, client_secret=self.config.client_secret,
            scopes=[scope for scope in PERMISSIONS[self.service] if scope in granted],
            expiry=datetime.fromtimestamp(token["expires_at"], timezone.utc).replace(tzinfo=None),
        )
        conn.execute(text("""
            INSERT INTO google_grants(user_id,organization_id,service,encrypted_token)
            VALUES (:user,:org,:service,:token)
            ON CONFLICT (organization_id,user_id,service) DO UPDATE SET encrypted_token=excluded.encrypted_token
        """), {**self.params, "token": self.cipher.encrypt(credentials.to_json().encode())})
        audit(conn, self.service + "_connected", self.user.user_id, self.user.organization_id)

    def load(self) -> Credentials | None:
        with self.db.connect() as conn:
            token = conn.scalar(text("""
                SELECT encrypted_token FROM google_grants
                WHERE organization_id=:org AND user_id=:user AND service=:service
            """), self.params)
        if not token:
            return None
        credentials = Credentials.from_authorized_user_info(json.loads(self.cipher.decrypt(token)))
        if credentials.expired:
            credentials.refresh(GoogleRequest())
            # Disconnecting or reconnecting must win over an old refresh.
            with self.db.begin() as conn:
                updated = conn.execute(text("""
                    UPDATE google_grants SET encrypted_token=:token
                    WHERE organization_id=:org AND user_id=:user AND service=:service AND encrypted_token=:old
                """), {**self.params, "old": token, "token": self.cipher.encrypt(credentials.to_json().encode())})
                if not updated.rowcount:
                    return None
        return credentials if credentials.valid else None

    def status(self):
        try:
            credentials = self.load()
        except (GoogleAuthError, InvalidToken, ValueError):
            return {"configured": self.config.configured, "connected": False, "reconnect": True}
        return {"configured": self.config.configured, "connected": bool(credentials),
                "can_send": self.service == "gmail" and bool(credentials and _has_compose_scope(credentials)),
                "can_read_all": self.service == "drive" and bool(credentials and has_drive_readonly(credentials))}

    def disconnect(self):
        with self.db.begin() as conn:
            conn.execute(text("""
                DELETE FROM google_grants WHERE user_id=:user AND organization_id=:org AND service=:service
            """), self.params)
            audit(conn, self.service + "_disconnected", self.user.user_id, self.user.organization_id)
