"""Server-only settings. Public key is derived from the same key used to sign pushes."""
import base64
import re
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from dotenv import dotenv_values
from py_vapid import Vapid


def encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


@dataclass(frozen=True)
class NotificationConfig:
    private_key: str = field(default="", repr=False)
    subject: str = ""
    worker: bool = True
    topic: str = ""
    service_account: str = ""

    @property
    def public_key(self) -> str | None:
        if not self.private_key or not self.subject:
            return None
        key = Vapid.from_string(self.private_key).public_key
        return encode(key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))

    @classmethod
    def load(cls, env: dict, origin: str, local: Path):
        if origin.startswith("http://"):
            env = {**dotenv_values(local / "webpush.env"), **env}
        settings = cls(
            private_key=env.get("VAPID_PRIVATE_KEY") or "",
            subject=env.get("VAPID_SUBJECT") or "",
            worker=env.get("ORBIT_NOTIFICATION_WORKER", "1") != "0",
            topic=env.get("GMAIL_PUBSUB_TOPIC") or "",
            service_account=env.get("GMAIL_PUBSUB_SERVICE_ACCOUNT") or "",
        )
        if bool(settings.topic) != bool(settings.service_account):
            raise RuntimeError("Configure both Gmail Pub/Sub settings or leave both unset.")
        if settings.topic and not origin.startswith("https://"):
            raise RuntimeError("Gmail Pub/Sub requires an HTTPS ORBIT_ORIGIN.")
        if settings.private_key:
            if not re.fullmatch(r"mailto:[^@\s]+@[^@\s]+|https://[\w.-]+", settings.subject):
                raise RuntimeError("Set VAPID_SUBJECT to a mailto: contact or HTTPS origin.")
            try:
                settings.public_key
            except Exception:
                raise RuntimeError("Invalid VAPID_PRIVATE_KEY.") from None
        return settings
