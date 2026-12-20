"""The only outbound Web Push transport. Never trust a browser-supplied URL."""
import base64
import json
import re
from urllib.parse import urlsplit

import requests
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.asymmetric import ec
from pydantic import BaseModel, Field, field_validator
from pywebpush import WebPushException, webpush

from app.database import Config
from app.notifications.jobs import LABELS, Stage


def decode(value: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_-]+={0,2}", value):
        raise ValueError("Invalid subscription key.")
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


class Keys(BaseModel):
    p256dh: str = Field(max_length=90)
    auth: str = Field(max_length=24)

    @field_validator("auth")
    @classmethod
    def auth_key(cls, value):
        if len(decode(value)) != 16:
            raise ValueError("Invalid subscription secret.")
        return value

    @field_validator("p256dh")
    @classmethod
    def encryption_key(cls, value):
        data = decode(value)
        if len(data) != 65:
            raise ValueError("Invalid subscription key.")
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), data)
        return value


class Subscription(BaseModel):
    endpoint: str = Field(max_length=4096)
    keys: Keys

    @field_validator("endpoint")
    @classmethod
    def push_service(cls, value):
        url = urlsplit(value)
        hosts = {"fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com"}
        if (not value.isascii() or "\\" in value or any(ord(c) <= 32 for c in value)
                or url.scheme != "https" or url.netloc != url.hostname or url.fragment
                or len(url.path) < 2 or not url.hostname
                or not (url.hostname in hosts or url.hostname.endswith((".push.apple.com", ".notify.windows.com")))):
            raise ValueError("Unsupported browser push service.")
        return value


class PushSession(requests.Session):
    def post(self, url, **kwargs):
        return super().post(url, allow_redirects=False, **kwargs)


def send(config: Config, encrypted: bytes, stage: Stage | None = None, tag: str = "test") -> int:
    """Return an HTTP status without logging provider responses or endpoint credentials."""
    settings = config.notifications
    if not settings.private_key or not settings.subject:
        return 503
    payload = {"title": LABELS[stage] if stage else "Orbit notifications",
               "body": "Open Orbit to see the update." if stage else "This device is ready for alerts.",
               "tag": tag}
    try:
        subscription = Subscription.model_validate_json(Fernet(config.token_key).decrypt(encrypted))
        with PushSession() as session:
            session.trust_env = False
            response = webpush(
                subscription_info=subscription.model_dump(), data=json.dumps(payload),
                vapid_private_key=settings.private_key, vapid_claims={"sub": settings.subject},
                requests_session=session, ttl=3600, timeout=10,
            )
        return response.status_code
    except WebPushException as exc:
        return exc.response.status_code if exc.response is not None else 502
    except (requests.RequestException, InvalidToken, ValueError):
        return 502
