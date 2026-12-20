"""Read a bounded page of Gmail metadata without loading bodies or invoking the chat agent."""
import logging
from datetime import datetime, timedelta, timezone

import httpx

from app.auth import MembershipScope
from app.database import Config
from app.gmail import MESSAGE_ID_RE, _to_summary
from app.google_grants import GoogleGrant
from app.notifications.jobs import JobUpdate, classify

GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me/"
log = logging.getLogger(__name__)


def list_updates(client: httpx.Client, started: datetime, checked: datetime | None,
                 until: datetime, page_token: str | None):
    # Overlap checks for delayed indexing. A unique message hash deduplicates retries.
    after = max(started, checked - timedelta(minutes=2)) if checked else started
    params = {"q": f"in:inbox -in:sent after:{int(after.timestamp())-1} before:{int(until.timestamp())+1}",
              "maxResults": 25, "fields": "nextPageToken,messages(id)"}
    if page_token:
        params["pageToken"] = page_token
    page = client.get("messages", params=params).raise_for_status().json()
    updates = []
    for ref in page.get("messages", []):
        if not MESSAGE_ID_RE.fullmatch(ref["id"]):
            continue
        response = client.get("messages/" + ref["id"], params={
            "format": "metadata", "metadataHeaders": ["Subject", "From"],
            "fields": "id,threadId,internalDate,snippet,payload(headers),labelIds",
        })
        if response.status_code == 404:
            continue
        message = response.raise_for_status().json()
        received = datetime.fromtimestamp(int(message["internalDate"]) / 1000, timezone.utc)
        if not after <= received <= until or "INBOX" not in message.get("labelIds", []):
            continue
        summary = _to_summary(message)
        stage = classify(summary.subject, summary.snippet)
        if stage:
            updates.append(JobUpdate(summary.id, summary.thread_id, received, stage,
                                     summary.subject[:300], summary.sender[:200]))
    return updates, page.get("nextPageToken")


def check_mail(db, config: Config, job):
    scope = MembershipScope(job.user_id, job.organization_id)
    creds = GoogleGrant(db, config, scope, "gmail").load()
    if not creds:
        raise RuntimeError("Gmail grant unavailable")
    now = datetime.now(timezone.utc)
    watch_until = job.watch_until
    topic = config.notifications.topic
    with httpx.Client(base_url=GMAIL, timeout=10, trust_env=False,
                      headers={"Authorization": "Bearer " + creds.token}) as client:
        if topic and (not watch_until or watch_until <= now + timedelta(days=1)):
            try:
                result = client.post("watch", json={"topicName": topic, "labelIds": ["INBOX"],
                                                    "labelFilterBehavior": "INCLUDE"}).raise_for_status().json()
                watch_until = datetime.fromtimestamp(int(result["expiration"]) / 1000, timezone.utc)
            except (httpx.HTTPError, KeyError, ValueError):
                log.warning("Gmail watch unavailable. Continuing with scheduled checks.")
        end = job.window_end or now
        updates, token = list_updates(client, job.started_at, job.checked_at, end, job.page_token)
    return updates, token, end, watch_until
