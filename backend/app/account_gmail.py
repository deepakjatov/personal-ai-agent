"""Account-scoped Gmail credentials. No access to the desktop token file."""
import json
import threading

from cryptography.fernet import Fernet
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from sqlalchemy import text

from app.auth import Principal, audit
from app.gmail import EmailStatus, GmailService, _has_compose_scope


class AccountGmail(GmailService):
    def __init__(self, db, config, user: Principal):
        self.db, self.user = db, user
        self.configured = config.configured
        self.cipher = Fernet(config.token_key)
        self._lock = threading.Lock()

    def _load_credentials(self):
        with self.db.connect() as conn:
            token = conn.scalar(text("""
                SELECT encrypted_token FROM gmail_grants WHERE organization_id=:org AND user_id=:user
            """), self.user.scope)
        if not token:
            return None
        credentials = Credentials.from_authorized_user_info(json.loads(self.cipher.decrypt(token)))
        if credentials.expired:
            credentials.refresh(GoogleRequest())
            # A concurrent disconnect or reconnect must win over an old refresh.
            with self.db.begin() as conn:
                updated = conn.execute(text("""
                    UPDATE gmail_grants SET encrypted_token=:token
                    WHERE organization_id=:org AND user_id=:user AND encrypted_token=:old
                """), {**self.user.scope, "old":token, "token":self.cipher.encrypt(credentials.to_json().encode())})
                if not updated.rowcount:
                    return None
        return credentials if credentials.valid else None

    def status(self):
        try:
            creds = self._load_credentials()
        except Exception:
            creds = None
        return EmailStatus(configured=self.configured, connected=bool(creds),
                           can_send=bool(creds and _has_compose_scope(creds)),
                           email=self.user.email if creds else None)

    def disconnect(self):
        with self.db.begin() as conn:
            conn.execute(text("DELETE FROM gmail_grants WHERE user_id=:user AND organization_id=:org"),
                         self.user.scope)
            audit(conn, "gmail_disconnected", self.user.user_id, self.user.organization_id)
        return EmailStatus(configured=self.configured, connected=False)
