"""PostgreSQL-backed scheduling. Network operations never hold database locks."""
import json
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet
from sqlalchemy import text

from app.auth import digest


def claim_monitor(db):
    with db.begin() as conn:
        return conn.execute(text("""
            WITH due AS (
                SELECT m.organization_id,m.user_id FROM alert_monitors m
                JOIN subscriptions s USING(organization_id)
                WHERE s.status='active' AND m.next_check<=now()
                ORDER BY m.next_check FOR UPDATE OF m SKIP LOCKED LIMIT 1
            )
            UPDATE alert_monitors m SET lease=gen_random_uuid(),next_check=now()+interval '10 minutes'
            FROM due WHERE m.organization_id=due.organization_id AND m.user_id=due.user_id
            RETURNING m.*
        """)).first()


def retry_monitor(db, job):
    with db.begin() as conn:
        conn.execute(text("""
            UPDATE alert_monitors SET lease=NULL,failed=true,next_check=now()+interval '5 minutes',
                page_token=NULL,window_end=NULL WHERE lease=:lease
        """), {"lease": job.lease})


def save_page(db, config, job, updates, token, end, watch_until):
    cipher = Fernet(config.token_key)
    with db.begin() as conn:
        # A disconnected grant, disabled monitor or superseded lease discards in-flight work.
        categories = conn.scalar(text("""
            UPDATE alert_monitors SET lease=NULL,failed=false,page_token=:token,window_end=:window,
              checked_at=coalesce(:checked,checked_at),watch_until=:watch,
              next_check=now()+:delay * interval '1 second'
            WHERE lease=:lease RETURNING categories
        """), {"token": token, "window": end if token else None, "checked": None if token else end,
               "watch": watch_until, "lease": job.lease, "delay": 0 if token else 120})
        if categories is None:
            return
        scope = {"org": job.organization_id, "user": job.user_id}
        for item in updates:
            details = {"message_id": item.message_id, "subject": item.subject, "sender": item.sender}
            event = conn.scalar(text("""
                INSERT INTO notifications(organization_id,user_id,message_hash,thread_hash,category,
                                          received_at,encrypted_details)
                VALUES (:org,:user,:message,:thread,:category,:received,:data)
                ON CONFLICT (organization_id,user_id,message_hash) DO NOTHING RETURNING id
            """), {**scope, "message": digest(item.message_id), "thread": digest(item.thread_id),
                   "category": item.stage.value, "received": item.received_at,
                   "data": cipher.encrypt(json.dumps(details).encode())})
            if event and item.stage in categories:
                conn.execute(text("""
                    INSERT INTO push_deliveries(notification_id,device_id)
                    SELECT :event,d.id FROM push_devices d JOIN sessions s ON s.id=d.session_id
                    WHERE s.organization_id=:org AND s.user_id=:user AND s.revoked_at IS NULL
                      AND s.expires_at>now() AND d.created_at<=:received
                """), {**scope, "event": event, "received": item.received_at})


def claim_delivery(db):
    with db.begin() as conn:
        return conn.execute(text("""
            WITH due AS (
                SELECT q.notification_id,q.device_id,d.encrypted_subscription,n.category
                FROM push_deliveries q JOIN notifications n ON n.id=q.notification_id
                JOIN push_devices d ON d.id=q.device_id JOIN sessions s ON s.id=d.session_id
                JOIN alert_monitors m ON (m.organization_id,m.user_id)=(n.organization_id,n.user_id)
                JOIN subscriptions p ON p.organization_id=n.organization_id
                WHERE (s.organization_id,s.user_id)=(n.organization_id,n.user_id)
                  AND s.revoked_at IS NULL AND s.expires_at>now() AND p.status='active'
                  AND n.category=ANY(m.categories) AND q.available_at<=now()
                ORDER BY q.available_at FOR UPDATE OF q SKIP LOCKED LIMIT 1
            )
            UPDATE push_deliveries q SET attempts=attempts+1,available_at=now()+interval '1 minute'
            FROM due WHERE (q.notification_id,q.device_id)=(due.notification_id,due.device_id)
            RETURNING due.*,q.attempts
        """)).first()


def finish_delivery(db, job, status):
    params = {"event": job.notification_id, "device": job.device_id, "attempt": job.attempts}
    with db.begin() as conn:
        if status in (404, 410):
            conn.execute(text("DELETE FROM push_devices WHERE id=:device"), params)
        elif (status >= 500 or status in (408, 429)) and job.attempts < 5:
            retry = datetime.now(timezone.utc) + timedelta(seconds=30 * 2 ** (job.attempts - 1))
            conn.execute(text("""
                UPDATE push_deliveries SET available_at=:retry
                WHERE notification_id=:event AND device_id=:device AND attempts=:attempt
            """), {**params, "retry": retry})
        else:
            conn.execute(text("""
                DELETE FROM push_deliveries WHERE notification_id=:event AND device_id=:device AND attempts=:attempt
            """), params)


def cleanup(db):
    with db.begin() as conn:
        conn.execute(text("""
            DELETE FROM push_devices d USING sessions s WHERE s.id=d.session_id
              AND (s.revoked_at IS NOT NULL OR s.expires_at<=now())
        """))
        conn.execute(text("""
            DELETE FROM push_deliveries q USING notifications n WHERE q.notification_id=n.id AND
             (n.received_at<now()-interval '1 day' OR NOT EXISTS (
                 SELECT 1 FROM alert_monitors m WHERE (m.user_id,m.organization_id)=(n.user_id,n.organization_id)))
        """))
