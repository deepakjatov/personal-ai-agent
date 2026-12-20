"""Exercise Orbit's HTTP API with real PostgreSQL and a simulated Google provider."""
import base64
import hashlib
import json
import os
import time
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import requests
from starlette.responses import Response
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.api.google import TOKEN, exchange
from app.auth import set_cookie
from app.database import Config, database, migrate
from app.gmail import SCOPES
from app.main import create_app


class GoogleProtocol(unittest.TestCase):
    def test_code_exchange_and_https_cookie(self):
        config = Config("", "", "test-client", "test-secret", origin="https://orbit.example")
        response = Response()
        set_cookie(response, config, "test-session")
        header = response.headers["set-cookie"]
        for attribute in ("__Host-orbit_session=", "HttpOnly", "Secure", "Path=/", "SameSite=lax"):
            self.assertIn(attribute, header)
        google = requests.Response()
        google.status_code = 200
        google._content = json.dumps({"access_token": "token", "token_type": "Bearer",
                                      "id_token": "sample", "expires_in": 3600}).encode()
        with patch("requests.Session.send", return_value=google) as send, \
                patch("app.api.google.id_token.verify_oauth2_token", return_value={"sub": "1"}) as verify:
            exchange(config, "code", "pkce-verifier", False)
        request = send.call_args.args[0]
        self.assertEqual(request.url, TOKEN)
        self.assertEqual(request.method, "POST")
        payload = parse_qs(request.body)
        for key, value in {"code": "code", "code_verifier": "pkce-verifier", "client_secret": "test-secret",
                           "redirect_uri": config.callback, "client_id": config.client_id}.items():
            self.assertEqual(payload[key], [value])
        self.assertEqual(verify.call_args.args[0], "sample")


@unittest.skipUnless(os.getenv("ORBIT_PG_TESTS") == "1", "Set ORBIT_PG_TESTS=1 with PostgreSQL running")
class Accounts(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        config = replace(Config.load(), client_id="test-client", client_secret="test-secret",
                         data=Path(temp.name) / "organizations", origin="http://127.0.0.1:5173")
        base = database(config)
        self.addCleanup(base.dispose)
        schema = "orbit_test_" + uuid4().hex
        with base.begin() as conn:
            conn.exec_driver_sql(f"CREATE SCHEMA {schema}")

        def cleanup():
            with base.begin() as conn:
                conn.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")

        self.addCleanup(cleanup)
        url = make_url(config.database_url).update_query_dict({"options": "-csearch_path=" + schema})
        self.config = replace(config, database_url=url.render_as_string(hide_password=False))
        self.app = create_app(self.config)
        await self.enterAsyncContext(self.app.router.lifespan_context(self.app))
        self.db = self.app.state.db
        migrate(self.db)
        self.a, self.b = await self.client(), await self.client()

    async def client(self):
        return await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app), base_url=self.config.origin,
            headers={"Origin": self.config.origin}))

    async def start(self, client, mail=False):
        if mail:
            url = (await client.post("/api/email/connect")).json()["authorization_url"]
        else:
            resp = await client.get("/api/auth/google/login")
            self.assertEqual(resp.status_code, 302)
            url = resp.headers["location"]
        self.assertEqual(urlsplit(url).hostname, "accounts.google.com")
        query = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        self.assertEqual(query["redirect_uri"], self.config.callback)
        self.assertEqual(query["code_challenge_method"], "S256")
        self.assertEqual(set(query["scope"].split()), {"openid", "email", "profile"} | (set(SCOPES) if mail else set()))
        return query

    async def finish(self, client, query, sub="alice", **overrides):
        claims = {"sub": sub, "email": "same@example.org", "email_verified": True,
                  "nonce": query["nonce"], "name": sub, **overrides}
        token = {"access_token": "access", "refresh_token": "secret-refresh-token",
                 "id_token": "signed-id", "expires_at": time.time()+3600, "scope": query["scope"]}
        with patch("app.api.google.OAuth2Session.fetch_token", return_value=token) as exchange, \
                patch("app.api.google.id_token.verify_oauth2_token", return_value=claims) as verify:
            resp = await client.get(self.config.callback, params={"state": query["state"], "code": "one-time"})
        self.assertEqual(resp.status_code, 303)
        if exchange.called:
            verifier = exchange.call_args.kwargs["code_verifier"]
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
            self.assertEqual(query["code_challenge"], challenge)
            self.assertEqual(verify.call_args.args[2], self.config.client_id)
        return resp

    async def account(self, client):
        account = (await client.get("/api/auth/session")).json()
        self.assertTrue(account["authenticated"])
        client.headers["X-Orbit-Session"] = account["session"]
        return account

    async def login(self, client, sub):
        resp = await self.finish(client, await self.start(client), sub)
        self.assertEqual(resp.headers["location"], self.config.origin + "/")
        self.assertIn("HttpOnly", resp.headers["set-cookie"])
        self.assertIn("SameSite=lax", resp.headers["set-cookie"])
        return await self.account(client)

    async def test_access_and_one_time_flow(self):
        for path in ["files", "email/status", "workspace", "files/download?name=sample.txt"]:
            self.assertEqual((await self.a.get("/api/" + path)).status_code, 401)
        for path in ["models", "chat", "email/connect", "email/send"]:
            self.assertEqual((await self.a.post("/api/" + path, json={})).status_code, 401)
        q = await self.start(self.a)
        self.assertIn("invalid_state", (await self.finish(self.b, q)).headers["location"])
        self.assertIn("invalid_identity", (await self.finish(self.a, q, nonce="wrong")).headers["location"])
        self.assertIn("invalid_state", (await self.finish(self.a, q)).headers["location"])
        q = await self.start(self.a)
        self.assertIn("invalid_identity", (await self.finish(self.a, q, email_verified=False)).headers["location"])
        self.assertFalse((await self.a.get("/api/auth/session")).json()["authenticated"])

    async def test_sessions_and_identity(self):
        user = await self.login(self.a, "alice")
        bad = await self.a.post("/api/models", json={"endpoint": "http://localhost:1234"})
        self.assertIn("administrator", bad.json()["detail"])
        old = self.a.cookies["orbit_session"]
        del self.a.headers["X-Orbit-Session"]
        self.assertEqual((await self.a.post("/api/auth/logout")).status_code, 403)
        await self.account(self.a)
        response = await self.a.post("/api/auth/logout", headers={"Origin": "https://wrong.example"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual((await self.a.post("/api/auth/logout")).status_code, 200)
        self.b.cookies.set("orbit_session", old)
        self.assertEqual((await self.b.get("/api/workspace")).status_code, 401)
        again = await self.login(self.a, "alice")
        self.assertEqual(again["user"], user["user"])
        self.assertNotEqual(again["session"], user["session"])
        with self.db.begin() as conn:
            conn.execute(text("UPDATE sessions SET expires_at=now()"))
        self.assertEqual((await self.a.get("/api/files")).status_code, 401)

    async def test_two_accounts_and_workspace_access(self):
        alice = await self.login(self.a, "alice")
        bob = await self.login(self.b, "bob")
        self.assertNotEqual(alice["user"]["id"], bob["user"]["id"])
        doc = {"version": 0, "settings": {"theme": "light"}, "chats": [{"title": "private"}]}
        self.assertEqual((await self.a.put("/api/workspace", json=doc)).json(), {"version": 1})
        self.assertEqual((await self.a.put("/api/workspace", json=doc)).status_code, 409)
        self.assertEqual((await self.a.get("/api/workspace")).json()["chats"], doc["chats"])
        upload = await self.a.put("/api/files?name=private.txt", content=b"team",
                                  headers={"content-type": "application/octet-stream"})
        self.assertEqual(upload.status_code, 201)
        download = "/api/files/download?name=private.txt"
        self.assertEqual((await self.b.get(download)).status_code, 404)
        self.assertEqual((await self.b.get("/api/workspace")).json()["chats"], [])
        switch = "/api/organizations/" + alice["organization"]["id"] + "/switch"
        self.assertEqual((await self.b.post(switch)).status_code, 403)
        path = "/api/organizations/members"
        added = await self.a.post(path, json={"user_id": bob["user"]["id"]})
        self.assertEqual(added.status_code, 201)
        self.assertEqual((await self.a.get(path)).json()[0]["id"], bob["user"]["id"])
        self.assertEqual((await self.b.post(switch)).status_code, 200)
        self.assertEqual((await self.b.get("/api/files")).status_code, 403)
        self.assertEqual((await self.account(self.b))["organization"]["role"], "member")
        self.assertEqual((await self.b.get(download)).content, b"team")
        self.assertEqual((await self.b.get(path)).status_code, 403)
        self.assertEqual((await self.b.get("/api/workspace")).json()["chats"], [])
        self.assertEqual((await self.b.post(path, json={"user_id": str(uuid4())})).status_code, 403)
        self.assertEqual((await self.a.delete(path + "/" + bob["user"]["id"])).status_code, 200)
        self.assertEqual((await self.b.get(download)).status_code, 401)

    async def test_gmail_consent_and_isolation(self):
        await self.login(self.a, "alice")
        await self.login(self.b, "bob")
        status = "/api/email/status"
        self.assertFalse((await self.a.get(status)).json()["connected"])
        wrong = await self.finish(self.a, await self.start(self.a, True), "bob")
        self.assertIn("different_account", wrong.headers["location"])
        grant = await self.finish(self.a, await self.start(self.a, True))
        self.assertIn("gmail=connected", grant.headers["location"])
        self.assertTrue((await self.a.get(status)).json()["can_send"])
        self.assertFalse((await self.b.get(status)).json()["connected"])
        with self.db.connect() as conn:
            stored = conn.scalar(text("SELECT encrypted_token FROM gmail_grants"))
            self.assertNotIn(b"secret-refresh-token", stored)
        self.assertEqual((await self.a.post("/api/email/disconnect")).status_code, 200)
        self.assertFalse((await self.a.get(status)).json()["connected"])
