"""Account-scoped Gmail credentials. No access to the desktop token file."""
import threading

from app.auth import Principal
from app.gmail import EmailStatus, GmailService
from app.google_grants import GoogleGrant


class AccountGmail(GmailService):
    def __init__(self, db, config, user: Principal):
        self.grant = GoogleGrant(db, config, user, "gmail")
        self._lock = threading.Lock()

    def _load_credentials(self):
        return self.grant.load()

    def status(self):
        status = self.grant.status()
        return EmailStatus(**status, email=self.grant.user.email if status["connected"] else None)

    def disconnect(self):
        self.grant.disconnect()
        return EmailStatus(configured=self.grant.config.configured, connected=False)
