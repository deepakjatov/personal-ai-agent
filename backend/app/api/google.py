"""One server-side authorization-code callback, separate login and Gmail grants."""
import secrets
from datetime import datetime, timezone

from authlib.integrations.requests_client import OAuth2Session
from authlib.integrations.base_client.errors import OAuthError
from cryptography.fernet import Fernet
from fastapi import APIRouter, HTTPException, Request
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from google.oauth2.credentials import Credentials
from requests import RequestException
from sqlalchemy import text
from starlette.responses import JSONResponse, RedirectResponse

from app.auth import Principal, audit, cookie, current, digest, limit, provision, set_cookie
from app.database import Config
from app.gmail import READ_SCOPE, SCOPES

router = APIRouter(prefix="/api/auth/google", tags=["account"])
AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
LOGIN = ["openid", "email", "profile"]


def client(config: Config, mail: bool):
    return OAuth2Session(config.client_id, config.client_secret,
                         scope=LOGIN + (SCOPES if mail else []),
                         redirect_uri=config.callback, code_challenge_method="S256",
                         token_endpoint_auth_method="client_secret_post")


def throttle(request: Request):
    addr = request.client.host if request.client else "unknown"
    limit(request.app.state.db, "oauth:" + addr, 40)


def begin(request: Request, user: Principal | None = None):
    cfg = request.app.state.config
    throttle(request)
    if not cfg.configured:
        raise HTTPException(503, "Google sign-in is not configured.")
    state, browser, nonce, verifier = [secrets.token_urlsafe(48) for _ in range(4)]
    params = {"prompt": "select_account"}
    if user:
        params = {"access_type": "offline", "prompt": "consent", "login_hint": user.subject}
    with client(cfg, bool(user)) as oauth:
        url, _ = oauth.create_authorization_url(AUTHORIZE, state=state, nonce=nonce,
                                                 code_verifier=verifier, **params)
    with request.app.state.db.begin() as conn:
        conn.execute(text("DELETE FROM oauth_flows WHERE expires_at<=now()"))
        conn.execute(text("DELETE FROM request_limits WHERE resets_at<now()-interval '1 hour'"))
        conn.execute(text("DELETE FROM sessions WHERE expires_at<now()-interval '30 days'"))
        conn.execute(text("""
            INSERT INTO oauth_flows (state_hash,browser_hash,nonce,verifier,session_id)
            VALUES (:state,:browser,:nonce,:verifier,:sid)
        """), {"state":digest(state), "browser":digest(browser), "nonce":nonce, "verifier":verifier,
               "sid":user.session_id if user else None})
    response = JSONResponse({"authorization_url": url}) if user else RedirectResponse(url, status_code=302)
    set_cookie(response, cfg, browser, "flow", 600)
    return response


@router.get("/login")
def login(request: Request):
    return begin(request)


def exchange(cfg: Config, code: str, verifier: str, mail: bool):
    with client(cfg, mail) as oauth:
        token = oauth.fetch_token(TOKEN, code=code, grant_type="authorization_code",
                                  code_verifier=verifier, timeout=12)
    # Google's verifier checks the signature, issuer, expiry, issued-at and audience.
    claims = id_token.verify_oauth2_token(token["id_token"], GoogleRequest(), cfg.client_id)
    return claims, token


def store_grant(conn, user: Principal, token: dict, cfg: Config):
    scopes = token.get("scope", "").split()
    if READ_SCOPE not in scopes or not token.get("refresh_token"):
        raise ValueError("Missing Gmail grant.")
    credentials = Credentials(
        token=token["access_token"], refresh_token=token["refresh_token"], token_uri=TOKEN,
        client_id=cfg.client_id, client_secret=cfg.client_secret, scopes=scopes,
        expiry=datetime.fromtimestamp(token["expires_at"], timezone.utc).replace(tzinfo=None),
    )
    encrypted = Fernet(cfg.token_key).encrypt(credentials.to_json().encode())
    conn.execute(text("""
        INSERT INTO gmail_grants(user_id,organization_id,encrypted_token) VALUES (:user,:org,:token)
        ON CONFLICT (organization_id,user_id) DO UPDATE SET encrypted_token=excluded.encrypted_token
    """), {**user.scope, "token":encrypted})
    audit(conn, "gmail_connected", user.user_id, user.organization_id)


@router.get("/callback")
def callback(request: Request, state: str = "", code: str = "", error: str = ""):
    cfg, db = request.app.state.config, request.app.state.db
    throttle(request)
    browser = request.cookies.get(cookie(cfg, "flow"), "")

    def fail(reason: str):
        with db.begin() as conn:
            audit(conn, reason)
        return RedirectResponse(cfg.origin + "/?auth_error=" + reason, status_code=303)

    if not browser or not state or len(state)>128:
        return fail("invalid_state")
    # DELETE RETURNING gives a single consumer, even with concurrent callback retries.
    with db.begin() as conn:
        flow = conn.execute(text("""
            DELETE FROM oauth_flows WHERE state_hash=:state AND browser_hash=:browser AND expires_at>now()
            RETURNING nonce,verifier,session_id
        """), {"state":digest(state), "browser":digest(browser)}).first()
    if not flow:
        return fail("invalid_state")
    if error or not code:
        return fail("cancelled")
    mail = flow.session_id is not None
    user = current(request) if mail else None
    if mail and (not user or user.session_id != flow.session_id):
        return fail("invalid_state")
    try:
        claims, token = exchange(cfg, code, flow.verifier, mail)
        if (not secrets.compare_digest(claims.get("nonce", ""), flow.nonce)
                or claims.get("email_verified") is not True or not claims.get("email")
                or not claims.get("sub") or claims.get("azp", cfg.client_id) != cfg.client_id):
            return fail("invalid_identity")
        if user and claims["sub"] != user.subject:
            return fail("different_account")
        response = RedirectResponse(cfg.origin + ("/?gmail=connected" if mail else "/"), status_code=303)
        with db.begin() as conn:
            if user:
                store_grant(conn, user, token, cfg)
            else:
                session = provision(conn, claims, request.cookies.get(cookie(cfg)))
                set_cookie(response, cfg, session)
        response.delete_cookie(cookie(cfg, "flow"), secure=cfg.secure, httponly=True, samesite="lax")
        return response
    except (OAuthError, GoogleAuthError, RequestException, KeyError, ValueError, TypeError):
        return fail("gmail_failed" if mail else "login_failed")
