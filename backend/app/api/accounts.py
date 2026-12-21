"""Session, organization authorization and private workspace persistence."""
import json
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.auth import User, audit, cookie, current, new_session, revoke_session, set_cookie

router = APIRouter(prefix="/api", tags=["account"])


@router.get("/auth/session")
def session(request: Request):
    user = current(request)
    if not user:
        return {"authenticated": False, "configured": request.app.state.config.configured}
    with request.app.state.db.connect() as conn:
        memberships = conn.execute(text("""
            SELECT o.id, o.name, m.role FROM organization_members m
            JOIN organizations o ON o.id=m.organization_id WHERE m.user_id=:user ORDER BY o.created_at
        """), user.scope).mappings().all()
    return {
        "authenticated": True, "session": user.session_id,
        "endpoints": request.app.state.config.ollama_endpoints,
        "custom_ollama": request.app.state.config.allow_custom_ollama,
        "user": {"id": user.user_id, "name": user.name, "email": user.email},
        "organization": {"id": user.organization_id, "name": user.organization, "role": user.role, "plan": user.plan},
        "memberships": [dict(m) for m in memberships],
    }


@router.post("/auth/logout")
def logout(user: User, request: Request, response: Response):
    config = request.app.state.config
    with request.app.state.db.begin() as conn:
        revoke_session(conn, user.session_id)
        audit(conn, "logout", user.user_id, user.organization_id)
    for name in ("session", "flow"):
        response.delete_cookie(cookie(config, name), secure=config.secure, httponly=True, samesite="lax")
    return {"authenticated": False}


@router.post("/organizations/{org}/switch")
def switch(org: UUID, user: User, request: Request, response: Response):
    config = request.app.state.config
    with request.app.state.db.begin() as conn:
        member = conn.scalar(text("""
            SELECT 1 FROM organization_members m JOIN subscriptions s USING(organization_id)
            WHERE user_id=:user AND organization_id=:org AND status='active'
        """), {"user": user.user_id, "org": org})
        if not member:
            raise HTTPException(403, "This workspace is unavailable.")
        token = new_session(conn, user.user_id, org, request.cookies.get(cookie(config)))
        audit(conn, "organization_switched", user.user_id, org)
    set_cookie(response, config, token)
    return {"ok": True}


class Membership(BaseModel):
    user_id: UUID
    role: Literal["member", "admin"] = "member"


@router.get("/organizations/members")
def members(user: User, request: Request):
    if user.role != "owner":
        raise HTTPException(403, "Only workspace owners can manage members.")
    with request.app.state.db.connect() as conn:
        rows = conn.execute(text("""
            SELECT u.id, u.name, m.role FROM organization_members m JOIN users u ON u.id=m.user_id
            WHERE m.organization_id=:org AND m.role != 'owner' ORDER BY u.name
        """), user.scope).mappings()
        return [dict(row) for row in rows]


@router.post("/organizations/members", status_code=201)
def add_member(payload: Membership, user: User, request: Request):
    if user.role != "owner":
        raise HTTPException(403, "Only workspace owners can add members.")
    with request.app.state.db.begin() as conn:
        inserted = conn.scalar(text("""
            INSERT INTO organization_members (organization_id, user_id, role)
            SELECT :org,id,:role FROM users WHERE id=:target
            ON CONFLICT DO NOTHING RETURNING user_id
        """), {**user.scope, "target": payload.user_id, "role": payload.role})
        if not inserted:
            raise HTTPException(409, "Unknown account or existing member.")
        audit(conn, "member_added", user.user_id, user.organization_id)
    return {"user_id": inserted, "role": payload.role}


@router.delete("/organizations/members/{target}")
def remove_member(target: UUID, user: User, request: Request):
    if user.role != "owner":
        raise HTTPException(403, "Only workspace owners can remove members.")
    with request.app.state.db.begin() as conn:
        removed = conn.scalar(text("""
            DELETE FROM organization_members WHERE organization_id=:org AND user_id=:target
            AND role != 'owner' RETURNING user_id
        """), {**user.scope, "target":target})
        if not removed:
            raise HTTPException(404, "Member not found.")
        audit(conn, "member_removed", user.user_id, user.organization_id)
    return {"ok": True}


class Workspace(BaseModel):
    version: int = Field(ge=0)
    settings: dict = Field(default_factory=dict)
    chats: list[dict] = Field(default_factory=list)
    current: str | None = None


@router.get("/workspace", response_model=Workspace)
def read_workspace(user: User, request: Request):
    with request.app.state.db.connect() as conn:
        row = conn.execute(text("""
            SELECT version,document FROM workspaces WHERE organization_id=:org AND user_id=:user
        """), user.scope).first()
    return {"version":row.version, **row.document} if row else {"version":0}


@router.put("/workspace")
def save_workspace(payload: Workspace, user: User, request: Request):
    document = json.dumps(payload.model_dump(exclude={"version"}), ensure_ascii=False)
    if len(document.encode()) > 16 * 1024 * 1024:
        raise HTTPException(413, "Workspace exceeds 16 MiB. Remove old chats to continue.")
    with request.app.state.db.begin() as conn:
        conn.execute(text("""
            INSERT INTO workspaces (user_id,organization_id) VALUES (:user,:org) ON CONFLICT DO NOTHING
        """), user.scope)
        version = conn.scalar(text("""
            UPDATE workspaces SET document=CAST(:doc AS jsonb), version=version+1, updated_at=now()
            WHERE organization_id=:org AND user_id=:user AND version=:version RETURNING version
        """), {**user.scope, "doc": document, "version": payload.version})
    if version is None:
        raise HTTPException(409, "Another tab saved this workspace. Reload before making more changes.")
    return {"version": version}
