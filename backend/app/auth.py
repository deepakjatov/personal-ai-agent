"""Orbit sessions are opaque. Only a digest of the bearer cookie is persisted."""
import hashlib
import secrets
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from starlette.responses import Response

from app.database import Config

SESSION_SECONDS = 7 * 24 * 3600


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def cookie(config: Config, name="session"):
    return ("__Host-" if config.secure else "") + "orbit_" + name


def set_cookie(response: Response, config: Config, value: str, name="session", age=SESSION_SECONDS):
    response.set_cookie(cookie(config, name), value, httponly=True, secure=config.secure,
                        samesite="lax", max_age=age, path="/")


@dataclass(frozen=True)
class MembershipScope:
    user_id: UUID
    organization_id: UUID

    @property
    def scope(self):
        return {"user": self.user_id, "org": self.organization_id}


@dataclass(frozen=True)
class Principal(MembershipScope):
    session_id: UUID
    role: str
    name: str
    email: str
    subject: str
    organization: str
    plan: str


def audit(conn: Connection, event: str, user=None, org=None):
    conn.execute(text("""
        INSERT INTO auth_events(event,user_id,organization_id) VALUES (:event,:user,:org)
    """), {"event": event, "user": user, "org": org})


def limit(engine: Engine, key: str, count: int):
    with engine.begin() as conn:
        hits = conn.scalar(text("""
            INSERT INTO request_limits AS r VALUES (:key,1,now()+interval '1 minute')
            ON CONFLICT (subject) DO UPDATE SET
            requests = CASE WHEN r.resets_at<=now() THEN 1 ELSE r.requests+1 END,
            resets_at = CASE WHEN r.resets_at<=now() THEN now()+interval '1 minute' ELSE r.resets_at END
            RETURNING requests
        """), {"key": digest(key)})
    if hits > count:
        raise HTTPException(429, "Too many requests. Try again in a minute.", headers={"Retry-After": "60"})


def current(request: Request) -> Principal | None:
    raw = request.cookies.get(cookie(request.app.state.config))
    if not raw:
        return None
    with request.app.state.db.connect() as conn:
        row = conn.execute(text("""
            SELECT s.user_id, s.organization_id, s.id session_id, m.role, u.name, u.email,
                   a.provider_user_id subject, o.name organization, p.plan
            FROM sessions s JOIN users u ON u.id=s.user_id
            JOIN auth_accounts a ON a.user_id=u.id AND a.provider='google'
            JOIN organization_members m ON m.user_id=s.user_id AND m.organization_id=s.organization_id
            JOIN organizations o ON o.id=s.organization_id
            JOIN subscriptions p ON p.organization_id=o.id AND p.status='active'
            WHERE s.token_hash=:hash AND s.revoked_at IS NULL AND s.expires_at>now()
        """), {"hash": digest(raw)}).mappings().first()
    return Principal(**row) if row else None


def require_user(request: Request) -> Principal:
    user = current(request)
    if not user:
        raise HTTPException(401, "Sign in to Orbit.", headers={"X-Orbit-Changed": "1"})
    # Reject stale tabs after sign-out, account changes or organization switches.
    writing = request.method not in {"GET", "HEAD"}
    if writing:
        origin = request.headers.get("origin")
        if origin and origin != request.app.state.config.origin:
            raise HTTPException(403, "Unexpected request origin.")
    expected = request.headers.get("x-orbit-session")
    if (writing or expected is not None) and expected != str(user.session_id):
        raise HTTPException(403, "Session changed. Reload Orbit.", headers={"X-Orbit-Changed": "1"})
    limit(request.app.state.db, "user:" + str(user.user_id), 180)
    return user


User = Annotated[Principal, Depends(require_user)]


def revoke_session(conn: Connection, session_id: UUID):
    conn.execute(text("UPDATE sessions SET revoked_at=now() WHERE id=:sid"), {"sid": session_id})
    conn.execute(text("DELETE FROM push_devices WHERE session_id=:sid"), {"sid": session_id})


def new_session(conn: Connection, user: UUID, org: UUID, previous: str | None) -> str:
    token = secrets.token_urlsafe(40)
    if previous:
        old = conn.scalar(text("SELECT id FROM sessions WHERE token_hash=:hash"), {"hash": digest(previous)})
        if old:
            revoke_session(conn, old)
    conn.execute(text("""
        INSERT INTO sessions (token_hash,user_id,organization_id,expires_at)
        VALUES (:hash,:user,:org,now()+:ttl * interval '1 second')
    """), {"hash": digest(token), "user": user, "org": org, "ttl": SESSION_SECONDS})
    return token


def provision(conn: Connection, claims: dict, previous: str | None) -> str:
    subject, email = claims["sub"], claims["email"]
    profile = {"sub": subject, "email": email, "name": (claims.get("name") or email)[:180],
               "picture": claims.get("picture")}
    # Serialize first logins for one provider account. Email never links identities.
    conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:sub, 0))"), {"sub": subject})
    uid = conn.scalar(text("""
        SELECT user_id FROM auth_accounts WHERE provider='google' AND provider_user_id=:sub
    """), profile)
    if uid is None:
        uid = conn.scalar(text("""
            INSERT INTO users(email,name,avatar) VALUES (:email,:name,:picture) RETURNING id
        """), profile)
        conn.execute(text("INSERT INTO auth_accounts VALUES ('google',:sub,:uid)"), {"sub":subject, "uid":uid})
        org = conn.scalar(text("""
            INSERT INTO organizations(name,owner_id) VALUES (:name,:uid) RETURNING id
        """), {"uid": uid, "name": profile["name"][:60] + "’s workspace"})
        conn.execute(text("INSERT INTO organization_members VALUES (:org,:uid,'owner')"), {"org":org, "uid":uid})
        conn.execute(text("INSERT INTO subscriptions(organization_id) VALUES (:org)"), {"org":org})
        audit(conn, "signup", uid, org)
    else:
        conn.execute(text("""
            UPDATE users SET email=:email,name=:name,avatar=:picture WHERE id=:uid
        """), {**profile, "uid": uid})
        org = conn.scalar(text("SELECT id FROM organizations WHERE owner_id=:uid ORDER BY created_at LIMIT 1"),
                          {"uid": uid})
    audit(conn, "login", uid, org)
    return new_session(conn, uid, org, previous)
