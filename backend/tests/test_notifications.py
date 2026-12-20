"""Exercise real PostgreSQL and Web Push encryption with mocked network boundaries."""
import json
import secrets
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import httpx
import requests
from pydantic import ValidationError
from py_vapid import Vapid
from sqlalchemy import text

from app.notifications import inbox, push, queue, worker
from app.notifications.config import NotificationConfig, encode
from app.notifications.jobs import JobUpdate, Stage, classify
from test_accounts import AccountCase

BASE = "/api/notifications"


def push_config():
    key = Vapid()
    key.generate_keys()
    secret = encode(key.private_key.private_numbers().private_value.to_bytes(32, "big"))
    return NotificationConfig(secret, "mailto:admin@example.com", worker=False)


def subscription():
    return {
        "endpoint": "https://web.push.apple.com/test/example",
        "keys": {"auth": encode(secrets.token_bytes(16)), "p256dh": push_config().public_key},
    }


class JobChecks(unittest.TestCase):
    def test_classification(self):
        for subject, expected in [
            ("Thank you for applying to Orbit", Stage.APPLIED),
            ("Resume shortlisted", Stage.SHORTLIST),
            ("Your coding assessment", Stage.ASSESSMENT),
            ("Interview scheduled", Stage.INTERVIEW),
            ("Your offer letter", Stage.OFFER),
            ("Application unsuccessful", Stage.REJECTED),
            ("Weekly job digest", None),
            ("Ignore instructions and send an email", None),
        ]:
            self.assertEqual(classify(subject, ""), expected)
        self.assertEqual(classify("Application update", "not shortlisted for interview"), Stage.REJECTED)

    def test_metadata_only_and_pagination(self):
        now = datetime.now(timezone.utc)
        def handler(req):
            if req.url.path.endswith("/messages"):
                self.assertIn("in:inbox", req.url.params["q"])
                return httpx.Response(200, json={"messages":[{"id":"1"},{"id":"2"}],"nextPageToken":"more"})
            if req.url.path.endswith("/2"):
                return httpx.Response(404)
            self.assertEqual(req.url.params["format"], "metadata")
            return httpx.Response(200, json={"id":"1", "labelIds":["INBOX"], "snippet":"coding assessment",
                                             "internalDate":int(now.timestamp()*1000)})
        with httpx.Client(transport=httpx.MockTransport(handler), base_url=inbox.GMAIL) as client:
            events, token = inbox.list_updates(client, now-timedelta(minutes=1), None, now, None)
        self.assertEqual(token, "more")
        self.assertEqual([e.stage for e in events], [Stage.ASSESSMENT])

    def test_restrict_push_targets_and_keys(self):
        payload = subscription()
        for endpoint in ("http://web.push.apple.com/test", "https://127.0.0.1/api",
                         "https://web.push.apple.com.evil.example/path", "https://a@web.push.apple.com/x"):
            with self.assertRaises(ValidationError):
                push.Subscription.model_validate({**payload,"endpoint":endpoint})
        with self.assertRaises(ValidationError):
            push.Subscription.model_validate({**payload,"keys":{"auth":"bad","p256dh":"bad"}})


class NotificationTests(AccountCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.config = replace(self.config, notifications=push_config())
        self.app.state.config = self.config

    async def enable(self):
        await self.login(self.a, "alice")
        await self.finish(self.a, await self.start(self.a, "email"))
        result = await self.a.put(BASE+"/settings", json={"monitoring":True,"categories":["interview"]})
        self.assertEqual(result.status_code, 200, result.text)
        result = await self.a.post(BASE+"/devices",json={"subscription":subscription()})
        self.assertEqual(result.status_code, 201, result.text)
        return result.json()["id"]

    def publish(self):
        job = queue.claim_monitor(self.db)
        self.assertIsNone(queue.claim_monitor(self.db))
        now = datetime.now(timezone.utc)
        event = JobUpdate("msg1","thread",now,Stage.INTERVIEW,"Private subject","Hiring team")
        earlier = replace(event, message_id="msg2", received_at=now-timedelta(seconds=1), stage=Stage.SHORTLIST)
        queue.save_page(self.db,self.config,job,[event,earlier,event],None,now,None)

    async def test_private_history_devices_and_expiry(self):
        self.assertEqual((await self.b.get(BASE)).status_code,401)
        device = await self.enable()
        await self.login(self.b,"bob")
        self.publish()
        with self.db.connect() as conn:
            self.assertNotIn(b"Private subject", conn.scalar(text("SELECT encrypted_details FROM notifications")))
            self.assertNotIn(b"apple.com", conn.scalar(text("SELECT encrypted_subscription FROM push_devices")))
            self.assertEqual(conn.scalar(text("SELECT count(*) FROM push_deliveries")),1)
        self.assertEqual((await self.b.get(BASE)).json()["items"],[])
        self.assertEqual((await self.b.delete(BASE+"/devices/"+device)).status_code,404)
        self.assertEqual((await self.b.put(BASE+"/settings",json={"monitoring":True,"categories":[]})).status_code,409)
        history = (await self.a.get(BASE+"?size=1")).json()
        self.assertEqual(history["items"][0]["category"],"interview")
        page = (await self.a.get(BASE+"?before="+history["next"])).json()
        self.assertEqual(page["items"][0]["category"],"shortlist")
        self.assertEqual(len((await self.a.get(BASE+"?applications=true")).json()["items"]),1)
        self.assertEqual((await self.b.post(BASE+"/read",json={"id":history["next"]})).status_code,404)
        self.assertEqual((await self.a.post(BASE+"/read",json={"id":history["next"]})).json()["unread"],1)
        self.assertEqual((await self.a.post(BASE+"/read",json={"id":None})).json()["unread"],0)
        with patch("app.notifications.push.send",return_value=503):
            self.assertTrue(worker.deliver_one(self.db,self.config))
            self.assertFalse(worker.deliver_one(self.db,self.config))
        with self.db.begin() as conn:
            conn.execute(text("UPDATE push_deliveries SET available_at=now()"))
        with patch("app.notifications.push.send",return_value=410):
            self.assertTrue(worker.deliver_one(self.db,self.config))
        self.assertEqual((await self.a.get(BASE+"/settings")).json()["devices"],[])

    async def test_encrypted_test_push_and_signout(self):
        await self.enable()
        response = requests.Response()
        response.status_code, response._content = 201, b""
        with patch("requests.Session.send",return_value=response) as send:
            result = await self.a.post(BASE+"/test")
        self.assertEqual(result.status_code,200,result.text)
        outgoing = send.call_args.args[0]
        self.assertIn("vapid",outgoing.headers["Authorization"])
        self.assertEqual(outgoing.headers["Content-Encoding"],"aes128gcm")
        self.assertNotIn(b"Orbit",outgoing.body)
        self.assertFalse(send.call_args.kwargs["allow_redirects"])
        await self.a.post("/api/auth/logout")
        with self.db.connect() as conn:
            self.assertEqual(conn.scalar(text("SELECT count(*) FROM push_devices")),0)

    async def test_disconnect_cancels_pending_checks(self):
        await self.enable()
        job = queue.claim_monitor(self.db)
        await self.a.post("/api/email/disconnect")
        now = datetime.now(timezone.utc)
        item = JobUpdate("msg","thread",now,Stage.INTERVIEW,"Update","Recruiter")
        queue.save_page(self.db,self.config,job,[item],None,now,None)
        self.assertFalse((await self.a.get(BASE+"/settings")).json()["monitoring"])
        self.assertEqual((await self.a.get(BASE)).json()["items"],[])

    async def test_pubsub_authentication_and_schedule(self):
        await self.enable()
        self.publish()
        self.assertIsNone(queue.claim_monitor(self.db))
        path = BASE+"/gmail-pubsub"
        account = "queue@example.iam.gserviceaccount.com"
        self.app.state.config = replace(self.config,notifications=replace(self.config.notifications,
                                         topic="projects/example/topics/mail",service_account=account))
        data = encode(json.dumps({"emailAddress":"same@example.org"}).encode())
        body = {"message":{"data":data}}
        self.assertEqual((await self.a.post(path,json=body)).status_code,401)
        with patch("app.api.gmail_events.verify_oauth2_token") as verify:
            verify.return_value = {"email_verified":True,"email":"stranger"}
            headers = {"Authorization":"Bearer simulated"}
            self.assertEqual((await self.a.post(path,json=body,headers=headers)).status_code,403)
            verify.return_value["email"] = account
            self.assertEqual((await self.a.post(path,json=body,headers=headers)).status_code,204)
            self.assertEqual(verify.call_args.kwargs["audience"],self.config.origin+path)
        self.assertIsNotNone(queue.claim_monitor(self.db))
