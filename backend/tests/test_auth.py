import os
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app.auth import Auth, COOKIE_NAME, digest
from backend.app.main import MODELS, app
from backend.app.storage import Storage
from backend.tests.test_conversation import FakeProvider

ADMIN_TOKEN = "test-admin-setup-secret-not-for-production"
PASSWORD = "A-long-test-only-password"


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "accounts.sqlite3"
        self.environment = patch.dict(os.environ, {
            "DATABASE_PATH": str(self.path), "AUTH_COOKIE_SECURE": "false",
            "AUTH_ADMIN_EMAIL": "admin@example.com", "AUTH_ADMIN_SETUP_TOKEN": ADMIN_TOKEN,
        })
        self.environment.start()
        self.client = TestClient(app).__enter__()
        self.client.headers["X-Parlons-Request"] = "1"
        self.provider = FakeProvider()
        app.state.conversation.provider = self.provider
        self.others: list[TestClient] = []

    def tearDown(self):
        for client in self.others:
            client.close()
        self.client.__exit__(None, None, None)
        self.environment.stop()
        self.temp.cleanup()

    def new_client(self):
        client = TestClient(app)
        client.headers["X-Parlons-Request"] = "1"
        self.others.append(client)
        return client

    def signup(self, client, email="learner@example.com", **extra):
        response = client.post("/api/auth/signup", json={
            "email": email, "password": PASSWORD, **extra,
        })
        self.assertEqual(response.status_code, 200, response.text)
        client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
        return response

    def start(self, client):
        response = client.post("/api/sessions", json={
            "request_id": str(uuid4()), "model": MODELS[0], "lesson_id": "fr-a1-01-guided",
        })
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_signup_hashes_password_and_persists_revocable_login(self):
        response = self.signup(self.client, "Learner@Example.com")
        self.assertEqual(response.json()["user"]["email"], "learner@example.com")
        cookie = response.headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=strict", cookie)
        self.assertNotIn(PASSWORD, response.text)
        token = self.client.cookies.get(COOKIE_NAME)
        with app.state.conversation.storage.connect() as connection:
            stored_hash = connection.execute("SELECT password_hash FROM users").fetchone()[0]
            stored_token = connection.execute("SELECT token_hash FROM logins").fetchone()[0]
        self.assertTrue(stored_hash.startswith("$argon2id$"))
        self.assertNotIn(PASSWORD, stored_hash)
        self.assertEqual(stored_token, digest(token))
        restored = self.new_client()
        restored.cookies.set(COOKIE_NAME, token)
        self.assertEqual(restored.get("/api/auth/me").json()["user"], response.json()["user"])
        logout = self.client.post("/api/auth/logout")
        self.assertEqual(logout.status_code, 204)
        self.assertIsNone(restored.get("/api/auth/me").json()["user"])
        self.assertEqual(restored.get("/api/curriculum").status_code, 401)

    def test_signin_rotates_sessions_and_wrong_credentials_have_same_error(self):
        self.signup(self.client)
        old = self.client.cookies.get(COOKIE_NAME)
        login = self.client.post("/api/auth/login", json={"email": "learner@example.com", "password": PASSWORD})
        self.assertEqual(login.status_code, 200)
        self.assertNotEqual(old, self.client.cookies.get(COOKIE_NAME))
        self.assertIsNone(app.state.auth.authenticate(old))
        wrong = self.client.post("/api/auth/login", json={
            "email": "learner@example.com", "password": "wrong",
        })
        unknown = self.client.post("/api/auth/login", json={
            "email": "unknown@example.com", "password": "wrong",
        })
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(wrong.json(), unknown.json())

    def test_expired_and_forged_sessions_cannot_access_data(self):
        self.signup(self.client)
        with app.state.conversation.storage.connect() as connection:
            connection.execute("UPDATE logins SET expires_at = ?", (int(time.time()) - 1,))
        self.assertEqual(self.client.get("/api/curriculum").status_code, 401)
        self.assertIsNone(self.client.get("/api/auth/me").json()["user"])
        forged = self.new_client()
        forged.cookies.set(COOKIE_NAME, "forged-session")
        self.assertEqual(forged.get("/api/curriculum").status_code, 401)

    def test_security_headers_are_applied_to_rejected_requests(self):
        unauthorized = self.client.get("/api/curriculum")
        forbidden = self.client.get("/api/config", headers={"Origin": "https://attacker.example"})
        for response in (unauthorized, forbidden):
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertEqual(response.headers["x-content-type-options"], "nosniff")
            self.assertIn("frame-ancestors 'none'", response.headers["content-security-policy"])

    def test_secure_cookie_and_persisted_account_survive_auth_reinitialization(self):
        app.state.auth.secure_cookie = True
        response = self.signup(self.client)
        self.assertIn("; Secure", response.headers["set-cookie"])
        token = self.client.cookies.get(COOKIE_NAME)
        restarted = Auth(Storage(self.path))
        self.assertEqual(restarted.authenticate(token).user.id, response.json()["user"]["id"])
        self.assertIsNone(self.client.get("/api/auth/me").json()["user"])

    def test_signup_rejects_short_and_blank_passwords_without_creating_users(self):
        for password in ("short", " " * 12):
            response = self.client.post("/api/auth/signup", json={
                "email": "learner@example.com", "password": password,
            })
            self.assertEqual(response.status_code, 422)
        with app.state.auth.storage.connect() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM users").fetchone()[0], 0)

    def test_csrf_and_origin_checks_cover_login_and_writes(self):
        no_header = self.client.post("/api/auth/signup", headers={"X-Parlons-Request": ""}, json={
            "email": "test@example.com", "password": PASSWORD,
        })
        self.assertEqual(no_header.status_code, 403)
        self.signup(self.client)
        missing = self.client.post("/api/sessions", headers={"X-CSRF-Token": ""}, json={})
        self.assertEqual(missing.status_code, 403)
        foreign = self.client.post("/api/auth/login", headers={"Origin": "https://attacker.example"}, json={})
        self.assertEqual(foreign.status_code, 403)
        invalid = self.client.post("/api/auth/logout", headers={"X-CSRF-Token": "forged"})
        self.assertEqual(invalid.status_code, 403)
        self.assertIsNotNone(self.client.get("/api/auth/me").json()["user"])

    def test_cross_account_operations_cannot_read_write_audio_or_claim_session_ids(self):
        self.signup(self.client)
        current = self.start(self.client)
        submitted = self.client.post(f"/api/sessions/{current['id']}/attempts/text", json={
            "request_id": str(uuid4()), "turn": 0, "text": "Je m'appelle Jo.",
        }).json()
        other = self.new_client()
        self.signup(other, "other@example.com")
        base = f"/api/sessions/{current['id']}"
        message_id = current["messages"][0]["id"]
        attempt_id = submitted["attempts"][0]["id"]
        checks = [
            ("GET", base, None),
            ("DELETE", base, None),
            ("POST", base + "/finish", {}),
            ("POST", base + "/continue", {"request_id": str(uuid4()), "attempt_id": attempt_id}),
            ("POST", base + "/attempts/text", {"request_id": str(uuid4()), "turn": 0, "text": "Bonjour"}),
            ("PATCH", base + f"/attempts/{attempt_id}", {"text": "Bonjour"}),
            ("POST", base + f"/attempts/{attempt_id}/feedback", {}),
            ("GET", base + f"/audio/{message_id}", None),
            ("POST", base + "/audio", {"kind": "message", "target_id": message_id}),
            ("POST", base + f"/messages/{message_id}/regenerate", {
                "request_id": str(uuid4()), "history_version": 0, "settings": {"difficulty": "easier"},
            }),
            ("PATCH", base + f"/messages/{message_id}", {
                "request_id": str(uuid4()), "history_version": 0, "text": "Bonjour",
            }),
            ("POST", base + f"/messages/{message_id}/redo", {
                "request_id": str(uuid4()), "history_version": 0,
            }),
        ]
        for method, path, body in checks:
            result = other.request(method, path, json=body)
            self.assertEqual(result.status_code, 404, (method, path, result.text))
        upload = other.post(
            base + "/attempts/audio",
            data={"request_id": str(uuid4()), "turn": 0},
            files={"audio": ("test.webm", b"test-recording", "audio/webm")},
        )
        self.assertEqual(upload.status_code, 404)
        self.assertEqual(other.get("/api/curriculum").json()["sessions"], [])
        collision = other.post("/api/sessions", json={
            "request_id": current["id"], "model": MODELS[0], "lesson_id": current["lesson"]["id"],
        })
        self.assertEqual(collision.status_code, 409)
        owner = self.client.get(base).json()
        self.assertEqual(owner["attempts"], submitted["attempts"])
        self.assertEqual(owner["messages"], submitted["messages"])

    def test_unauthenticated_requests_are_blocked_before_provider_calls(self):
        for method, path in [
            ("GET", "/api/curriculum"), ("POST", "/api/sessions"),
            ("POST", "/api/topic-sessions"), ("GET", f"/api/sessions/{uuid4()}/audio/{uuid4()}"),
        ]:
            self.assertEqual(self.client.request(method, path).status_code, 401)
        self.assertEqual(self.provider.reply_count, 0)

    def test_legacy_import_requires_designated_admin_and_setup_secret(self):
        legacy = app.state.conversation.storage
        from backend.app.curriculum import load_lessons
        from backend.app.schemas import Session
        from backend.tests.test_conversation import ROOT
        legacy.save(Session(
            id=str(uuid4()), model=MODELS[0],
            lesson=load_lessons(ROOT / "curriculum")["fr-a1-01-guided"],
            created_at="now", updated_at="now",
        ))
        denied = self.client.post("/api/auth/signup", json={
            "email": "admin@example.com", "password": PASSWORD,
        })
        self.assertEqual(denied.status_code, 403)
        self.signup(self.client)
        self.assertEqual(self.client.get("/api/auth/me").json()["legacy_count"], 0)
        self.assertEqual(self.client.post("/api/auth/import-history").status_code, 403)
        self.assertEqual(self.client.get("/api/curriculum").json()["sessions"], [])
        admin = self.new_client()
        self.signup(admin, "admin@example.com", admin_setup_token=ADMIN_TOKEN)
        self.assertEqual(admin.get("/api/auth/me").json()["legacy_count"], 1)
        imported = admin.post("/api/auth/import-history")
        self.assertEqual(imported.json(), {"imported": 1})
        self.assertEqual(len(admin.get("/api/curriculum").json()["sessions"]), 1)
        self.assertEqual(admin.post("/api/auth/import-history").status_code, 409)
        self.assertEqual(self.client.get("/api/curriculum").json()["sessions"], [])
        self.assertEqual(legacy.summaries(), [])

    def test_throttling_persists_and_validation_does_not_echo_passwords(self):
        validation = self.client.post("/api/auth/signup", json={
            "email": "bad-email", "password": "sensitive-test-value",
        })
        self.assertEqual(validation.status_code, 422)
        self.assertNotIn("sensitive-test-value", validation.text)
        for _ in range(10):
            response = self.client.post("/api/auth/login", json={
                "email": "missing@example.com", "password": PASSWORD,
            })
            self.assertEqual(response.status_code, 401)
        limited = self.client.post("/api/auth/login", json={
            "email": "missing@example.com", "password": PASSWORD,
        })
        self.assertEqual(limited.status_code, 429)
        with app.state.auth.storage.connect() as connection:
            self.assertGreater(connection.execute("SELECT COUNT(*) FROM auth_limits").fetchone()[0], 0)

    def test_invalid_non_ascii_security_tokens_return_explicit_rejections(self):
        denied = self.client.post("/api/auth/signup", json={
            "email": "admin@example.com", "password": PASSWORD, "admin_setup_token": "\u00e9",
        })
        self.assertEqual(denied.status_code, 403)
        self.signup(self.client)
        denied = self.client.post("/api/auth/logout", headers={b"x-csrf-token": b"\xff"})
        self.assertEqual(denied.status_code, 403)

    def test_original_database_is_migrated_without_exposing_legacy_rows(self):
        path = Path(self.temp.name) / "old.sqlite3"
        with closing(sqlite3.connect(path)) as connection:
            with connection:
                connection.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, updated_at TEXT NOT NULL, payload TEXT NOT NULL)")
                connection.execute("INSERT INTO sessions VALUES ('old', 'now', '{}')")
        migrated = Storage(path)
        Storage(path)
        self.assertEqual(migrated.for_user("new-user").summaries(), [])
        with migrated.connect() as connection:
            self.assertEqual(connection.execute("SELECT id, owner_id FROM sessions").fetchone(), ("old", None))
