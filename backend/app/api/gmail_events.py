"""Optional Pub/Sub wakeups. Only a verified Google service account may schedule a check."""
import base64
import json

from fastapi import APIRouter, HTTPException, Request
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.id_token import verify_oauth2_token
from pydantic import BaseModel, Field
from sqlalchemy import text

router = APIRouter(tags=["notifications"])
PATH = "/api/notifications/gmail-pubsub"


class PubSubMessage(BaseModel):
    data: str = Field(max_length=4096)


class Envelope(BaseModel):
    message: PubSubMessage


@router.post(PATH, status_code=204)
def wake(envelope: Envelope, request: Request):
    config = request.app.state.config
    expected = config.notifications.service_account
    if not expected:
        raise HTTPException(404)
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(401)
    try:
        claims = verify_oauth2_token(auth[7:], GoogleRequest(), audience=config.origin + PATH)
    except (GoogleAuthError, ValueError):
        raise HTTPException(401) from None
    if claims.get("email") != expected or claims.get("email_verified") is not True:
        raise HTTPException(403)
    try:
        data = json.loads(base64.urlsafe_b64decode(envelope.message.data + "==="))
        address = data["emailAddress"]
        if not isinstance(address, str) or not address or "\x00" in address:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400) from None
    # The envelope never supplies notification content, a user ID or a delivery target.
    with request.app.state.db.begin() as conn:
        conn.execute(text("""
            UPDATE alert_monitors m SET next_check=now() FROM users u
            WHERE u.id=m.user_id AND lower(u.email)=lower(:email) AND m.lease IS NULL
        """), {"email": address})
