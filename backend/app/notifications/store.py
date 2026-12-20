"""Notification history, preferences and device persistence for one authenticated session."""
import json
from uuid import UUID

from cryptography.fernet import Fernet
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.auth import Principal, digest
from app.database import Config
from app.notifications.jobs import LABELS, Stage
from app.notifications.push import Subscription


class NotificationStore:
    def __init__(self, db: Engine, config: Config, user: Principal):
        self.db = db
        self.config = config
        self.cipher = Fernet(config.token_key)
        self.params = {**user.scope, "sid": user.session_id}

    def unread(self):
        with self.db.connect() as conn:
            return conn.scalar(text("""
                SELECT count(*) FROM notifications
                WHERE organization_id=:org AND user_id=:user AND read_at IS NULL
            """), self.params)

    def history(self, applications: bool, before: int | None, limit: int):
        with self.db.connect() as conn:
            rows = conn.execute(text("""
                WITH history AS (
                    SELECT id,category,received_at,read_at,encrypted_details,
                           row_number() OVER (PARTITION BY thread_hash ORDER BY received_at DESC,id DESC) AS pos
                    FROM notifications WHERE organization_id=:org AND user_id=:user
                )
                SELECT * FROM history WHERE (NOT :grouped OR pos=1)
                  AND (CAST(:before AS bigint) IS NULL OR (received_at,id) <
                      (SELECT received_at,id FROM history WHERE id=:before))
                ORDER BY received_at DESC,id DESC LIMIT :size
            """), {**self.params, "grouped": applications, "before": before, "size": limit + 1}).all()
        items = [{
            "id": str(row.id), "category": row.category, "title": LABELS[row.category],
            "received_at": row.received_at, "read": row.read_at is not None,
            **json.loads(self.cipher.decrypt(row.encrypted_details)),
        } for row in rows[:limit]]
        return {"items": items, "next": items[-1]["id"] if len(rows) > limit else None}

    def read(self, event_id: int | None) -> bool:
        with self.db.begin() as conn:
            result = conn.execute(text("""
                UPDATE notifications SET read_at=coalesce(read_at,now())
                WHERE user_id=:user AND organization_id=:org
                  AND ((CAST(:id AS bigint) IS NULL AND read_at IS NULL) OR id=:id)
            """), {**self.params, "id": event_id})
            return bool(result.rowcount)

    def settings(self):
        with self.db.connect() as conn:
            row = conn.execute(text("""
                SELECT m.categories,m.checked_at,m.failed FROM google_grants g
                LEFT JOIN alert_monitors m USING(organization_id,user_id,service)
                WHERE g.organization_id=:org AND g.user_id=:user AND g.service='gmail'
            """), self.params).first()
            devices = conn.execute(text("""
                SELECT d.id,d.label,d.created_at,d.session_id=:sid AS current
                FROM push_devices d JOIN sessions s ON s.id=d.session_id
                WHERE s.user_id=:user AND s.organization_id=:org AND s.revoked_at IS NULL
                AND s.expires_at>now() ORDER BY d.created_at DESC
            """), self.params).mappings().all()
        enabled = row is not None and row.categories is not None
        return {
            "gmail": row is not None, "monitoring": enabled,
            "checked_at": row.checked_at if enabled else None,
            "failed": bool(row and row.failed),
            "categories": row.categories if enabled else list(Stage),
            "options": LABELS, "devices": [dict(d) for d in devices],
            "public_key": self.config.notifications.public_key,
        }

    def configure(self, enabled: bool, categories: list[Stage]) -> bool:
        with self.db.begin() as conn:
            if not enabled:
                conn.execute(text("""
                    DELETE FROM alert_monitors WHERE user_id=:user AND organization_id=:org
                """), self.params)
                categories = []
            else:
                result = conn.execute(text("""
                    INSERT INTO alert_monitors (organization_id,user_id,categories)
                    SELECT organization_id,user_id,CAST(:categories AS text[]) FROM google_grants
                    WHERE organization_id=:org AND user_id=:user AND service='gmail'
                    ON CONFLICT (organization_id,user_id) DO UPDATE SET categories=excluded.categories
                """), {**self.params, "categories": categories})
                if not result.rowcount:
                    return False
            conn.execute(text("""
                DELETE FROM push_deliveries d USING notifications n WHERE d.notification_id=n.id
                  AND n.organization_id=:org AND n.user_id=:user AND NOT (n.category=ANY(CAST(:categories AS text[])))
            """), {**self.params, "categories": categories})
            return True

    def register(self, subscription: Subscription, label: str):
        params = {**self.params, "hash": digest(subscription.endpoint), "label": label,
                  "secret": self.cipher.encrypt(subscription.model_dump_json().encode())}
        with self.db.begin() as conn:
            # Never reassign an endpoint to another account or carry over its pending deliveries.
            conn.execute(text("""
                DELETE FROM push_devices d USING sessions s WHERE d.session_id=s.id AND
                    (d.session_id=:sid OR (d.endpoint_hash=:hash AND (s.revoked_at IS NOT NULL OR s.expires_at<=now())))
            """), params)
            return conn.scalar(text("""
                INSERT INTO push_devices(session_id,endpoint_hash,encrypted_subscription,label)
                SELECT id,:hash,:secret,:label FROM sessions WHERE id=:sid AND user_id=:user
                  AND organization_id=:org AND revoked_at IS NULL AND expires_at>now() RETURNING id
            """), params)

    def remove(self, device_id: UUID):
        with self.db.begin() as conn:
            return conn.execute(text("""
                DELETE FROM push_devices d USING sessions s WHERE s.id=d.session_id
                  AND s.user_id=:user AND s.organization_id=:org AND d.id=:device
            """), {**self.params, "device": device_id}).rowcount

    def current_device(self):
        with self.db.connect() as conn:
            return conn.execute(text("""
                SELECT id,encrypted_subscription FROM push_devices WHERE session_id=:sid
            """), self.params).first()
