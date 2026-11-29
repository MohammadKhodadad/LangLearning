import os
import tempfile
import unittest
import httpx
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app.main import MODELS, app
from backend.app.providers import ProviderError
from backend.tests.test_conversation import FakeProvider


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.environment = patch.dict(os.environ, {
            "DATABASE_PATH": str(Path(self.temp.name) / "api.sqlite3"),
            "AUTH_ADMIN_EMAIL": "", "AUTH_ADMIN_SETUP_TOKEN": "", "AUTH_COOKIE_SECURE": "false",
        })
        self.environment.start()
        self.client = TestClient(app).__enter__()
        self.provider = FakeProvider()
        app.state.conversation.provider = self.provider
        self.client.headers["X-Parlons-Request"] = "1"
        response = self.client.post("/api/auth/signup", json={
            "email": "learner@example.com", "password": "Test-password-for-account",
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.client.headers["X-CSRF-Token"] = response.json()["csrf_token"]

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.environment.stop()
        self.temp.cleanup()

    def start(self):
        response = self.client.post("/api/sessions", json={
            "request_id": str(uuid4()),
            "lesson_id": "fr-a1-01-guided",
            "model": MODELS[0],
        })
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_api_restores_model_and_keeps_feedback_before_continue(self):
        current = self.start()
        result = self.client.post(f"/api/sessions/{current['id']}/attempts/text", json={
            "request_id": str(uuid4()), "turn": 0, "text": "Bonjour, je m'appelle Jo.",
        })
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(len(result.json()["messages"]), 1)
        self.assertNotIn("receipts", result.json())
        restored = self.client.get(f"/api/sessions/{current['id']}").json()
        self.assertEqual(restored["model"], MODELS[0])
        self.assertIsNotNone(restored["attempts"][0]["feedback"])

    def test_qa_accepts_one_long_answer_and_finishes_without_a_second_question(self):
        current = self.client.post("/api/sessions", json={
            "request_id": str(uuid4()), "lesson_id": "fr-a2-01-qa", "model": MODELS[0],
        }).json()
        attempt_id = str(uuid4())
        response = self.client.post(f"/api/sessions/{current['id']}/attempts/text", json={
            "request_id": attempt_id, "turn": 0, "text": "Je propose un café samedi. " * 100,
        })
        self.assertEqual(response.status_code, 200, response.text)
        accepted = self.client.post(f"/api/sessions/{current['id']}/continue", json={
            "request_id": str(uuid4()), "attempt_id": attempt_id,
        })
        self.assertEqual(accepted.status_code, 200, accepted.text)
        self.assertEqual(accepted.json()["status"], "finished")
        self.assertEqual(accepted.json()["turn"], 1)
        self.assertEqual(len(accepted.json()["messages"]), 2)
        progress = self.client.get("/api/curriculum").json()["task_progress"]["fr-a2-01-qa"]
        self.assertEqual(progress["accepted_replies"], 1)
        self.assertFalse(progress["complete"])

    def test_budget_models_are_available_and_luna_is_saved_for_new_practice(self):
        config = self.client.get("/api/config").json()
        self.assertIn("gpt-6-luna", config["models"])
        self.assertEqual(config["models"][0], MODELS[0])
        self.assertIn("gpt-realtime-2.1-mini", config["realtime_models"])
        self.assertIn(config["realtime_default_model"], config["realtime_models"])
        response = self.client.post("/api/sessions", json={
            "request_id": str(uuid4()), "lesson_id": "fr-a1-01-guided", "model": "gpt-6-luna",
        })
        self.assertEqual(response.status_code, 200, response.text)
        current = response.json()
        self.assertEqual(current["model"], "gpt-6-luna")
        self.assertEqual(self.client.get(f"/api/sessions/{current['id']}").json()["model"], "gpt-6-luna")
        invalid = self.client.post("/api/live-calls", json={
            "pilot_id": "fr-a2-live-cafe", "sdp": "v=0\r\nfixture", "model": "gpt-6-luna",
        })
        self.assertEqual(invalid.status_code, 422)

    def test_recommendations_are_local_private_and_work_for_legacy_snapshots(self):
        current = self.start()
        route = f"/api/sessions/{current['id']}/recommendations"
        response = self.client.get(route)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["items"])
        self.assertEqual(self.provider.reply_count, 1)
        user_id = self.client.get("/api/auth/me").json()["user"]["id"]
        storage = app.state.conversation.storage.for_user(user_id)
        saved = storage.get(current["id"])
        self.assertIsNotNone(saved)
        assert saved is not None
        saved.lesson.recommendations = []
        storage.save(saved)
        legacy = self.client.get(route)
        self.assertEqual(legacy.json()["items"], response.json()["items"])
        topic = self.client.post("/api/topic-sessions", json={
            "request_id": str(uuid4()), "topic": "My weekend", "cefr": "A2", "model": MODELS[0],
        }).json()
        general = self.client.get(f"/api/sessions/{topic['id']}/recommendations").json()
        self.assertEqual(general["scope"], "General level support")
        self.assertNotIn("souhaiter", {item["word"] for item in general["items"]})
        self.client.cookies.clear()
        self.assertEqual(self.client.get(route).status_code, 401)
        login = self.client.post("/api/auth/signup", json={
            "email": "other@example.invalid", "password": "Other-test-password-2026",
        })
        self.assertEqual(login.status_code, 200)
        self.assertEqual(self.client.get(route).status_code, 404)

    def test_a2_catalog_and_saved_language_focus_are_available(self):
        catalog = self.client.get("/api/curriculum").json()
        a2 = [lesson for lesson in catalog["lessons"] if lesson["cefr"] == "A2" and lesson["category"] == "conversation"]
        self.assertEqual(len(a2), 100)
        for lesson_id in ("fr-a2-01-guided", "fr-a2-10-challenge", "fr-a2-25-challenge",
                          "fr-a2-01-vocabulary", "fr-a2-25-vocabulary"):
            response = self.client.post("/api/sessions", json={
                "request_id": str(uuid4()), "lesson_id": lesson_id, "model": MODELS[0],
            })
            self.assertEqual(response.status_code, 200, response.text)
            current = response.json()
            restored = self.client.get(f"/api/sessions/{current['id']}").json()
            self.assertEqual(restored["lesson"], current["lesson"])
            self.assertTrue(restored["lesson"]["grammar"])
            self.assertTrue(restored["lesson"]["vocabulary"])
            result = self.client.post(f"/api/sessions/{current['id']}/attempts/text", json={
                "request_id": str(uuid4()), "turn": 0, "text": "Je suis libre samedi.",
            })
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(len(result.json()["messages"]), 1)
            self.assertTrue(result.json()["attempts"][0]["feedback"])
            if lesson_id.endswith("-vocabulary"):
                self.assertEqual(restored["lesson"]["minimum_replies"], 5)
                self.assertGreaterEqual(len(restored["lesson"]["vocabulary"]), 24)
                self.assertGreaterEqual(len(restored["lesson"]["recommendations"]), 8)

    def test_live_pilots_are_separate_and_creation_requires_auth_and_csrf(self):
        catalog = self.client.get("/api/curriculum").json()
        self.assertEqual(len(catalog["live_pilots"]), 25)
        self.assertEqual({p["level"] for p in catalog["live_pilots"]}, set(range(26, 51)))
        self.assertEqual(len({p["id"] for p in catalog["live_pilots"]}), 25)
        self.assertFalse({p["id"] for p in catalog["live_pilots"]} & set(catalog["task_progress"]))
        for pilot in catalog["live_pilots"]:
            self.assertEqual(pilot["cefr"], "A2")
            support = pilot["support"]
            self.assertEqual(support["scope"], "Scenario and level support")
            self.assertEqual({item["kind"] for item in support["items"]}, {
                "verb", "noun", "adjective", "adverb", "connector", "expression",
            })
            self.assertTrue(all(item["word"] and item["meaning"] and item["example"]
                                for item in support["items"]))
            keys = [(item["kind"], item["word"].casefold()) for item in support["items"]]
            self.assertEqual(len(keys), len(set(keys)))
            self.assertNotIn("scenario", pilot)
        cafe = next(p for p in catalog["live_pilots"] if p["id"] == "fr-a2-live-cafe")
        hotel = next(p for p in catalog["live_pilots"] if p["id"] == "fr-a2-live-hotel")
        self.assertEqual((cafe["level"], hotel["level"]), (28, 37))
        self.assertIn("à emporter", {item["word"] for item in cafe["support"]["items"]})
        first = next(p for p in catalog["live_pilots"] if p["level"] == 26)
        last = next(p for p in catalog["live_pilots"] if p["level"] == 50)
        self.assertIn("club", {item["word"] for item in first["support"]["items"]})
        self.assertNotEqual(first["support"]["items"], last["support"]["items"])
        self.assertEqual(self.provider.reply_count, 0)
        offer = {"pilot_id": "fr-a2-live-cafe", "sdp": "v=0\r\nfixture"}
        self.assertEqual(self.client.post("/api/live-calls", json={**offer, "sdp": "invalid"}).status_code, 422)
        self.client.headers.pop("X-CSRF-Token")
        self.assertEqual(self.client.post("/api/live-calls", json=offer).status_code, 403)
        self.client.cookies.clear()
        self.assertEqual(self.client.post("/api/live-calls", json=offer).status_code, 401)
    def test_task_photo_and_progress_catalog_require_authentication(self):
        catalog = self.client.get("/api/curriculum").json()
        self.assertEqual(set(catalog["task_progress"]), {lesson["id"] for lesson in catalog["lessons"]})
        self.assertTrue(all(progress["percent"] == 0 for progress in catalog["task_progress"].values()))
        photo = self.client.get("/api/images/coffee-cup")
        self.assertEqual(photo.status_code, 200)
        self.assertEqual(photo.headers["content-type"], "image/jpeg")
        self.assertTrue(photo.content.startswith(b"\xff\xd8\xff"))
        self.assertEqual(self.client.get("/api/images/not-a-photo").status_code, 404)
        self.assertEqual(self.client.get("/api/images/..%5Cprivate").status_code, 404)
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/api/images/coffee-cup").status_code, 401)
        self.assertEqual(self.client.get("/api/curriculum").status_code, 401)

    def test_rejects_unknown_model_and_cross_origin_posts(self):
        invalid = self.client.post("/api/sessions", json={
            "request_id": str(uuid4()), "lesson_id": "fr-a1-01-guided", "model": "not-allowed",
        })
        self.assertEqual(invalid.status_code, 422)
        cross_origin = self.client.post("/api/sessions", headers={"origin": "https://example.com"}, json={})
        self.assertEqual(cross_origin.status_code, 403)

    def test_invalid_uploads_are_explicit_and_never_transcribed(self):
        current = self.start()
        endpoint = f"/api/sessions/{current['id']}/attempts/audio"
        data = {"request_id": str(uuid4()), "turn": "0"}
        invalid = self.client.post(endpoint, data=data, files={"audio": ("bad.txt", b"test", "text/plain")})
        self.assertEqual(invalid.status_code, 415)
        empty = self.client.post(endpoint, data=data, files={"audio": ("empty.webm", b"", "audio/webm")})
        self.assertEqual(empty.status_code, 422)
        oversized = self.client.post(endpoint, data=data, files={"audio": ("large.webm", b"x" * (10 * 1024 * 1024 + 1), "audio/webm")})
        self.assertEqual(oversized.status_code, 413)
        self.assertEqual(self.provider.transcription_count, 0)

    def test_provider_failure_returns_recoverable_error_and_saved_attempt(self):
        current = self.start()
        self.provider.fail_feedback = True
        result = self.client.post(f"/api/sessions/{current['id']}/attempts/text", json={
            "request_id": str(uuid4()), "turn": 0, "text": "Bonjour.",
        })
        self.assertEqual(result.status_code, 502)
        stored = self.client.get(f"/api/sessions/{current['id']}").json()
        self.assertEqual(stored["attempts"][0]["text"], "Bonjour.")
        self.assertIsNone(stored["attempts"][0]["feedback"])

    def test_audio_stream_uses_saved_message_and_closes_provider_response(self):
        current = self.start()
        upstream = httpx.Response(200, content=b"test-audio", headers={"content-type": "audio/mpeg"})
        with patch.object(
            app.state.provider, "open_speech_stream",
            new=AsyncMock(return_value=upstream),
        ) as stream:
            response = self.client.get(
                f"/api/sessions/{current['id']}/audio/{current['messages'][0]['id']}"
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"test-audio")
        stream.assert_awaited_once_with(current["messages"][0]["text"])
        self.assertTrue(upstream.is_closed)

    def test_audio_stream_provider_failure_is_reported_before_playback(self):
        current = self.start()
        with patch.object(
            app.state.provider, "open_speech_stream",
            new=AsyncMock(side_effect=ProviderError("Speech unavailable")),
        ):
            response = self.client.get(
                f"/api/sessions/{current['id']}/audio/{current['messages'][0]['id']}"
            )
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["detail"], "Speech unavailable")

    def test_topic_start_accepts_a_topic_without_advancing_curriculum(self):
        response = self.client.post("/api/topic-sessions", json={
            "request_id": str(uuid4()), "model": MODELS[0], "topic": "  Food and travel  ",
            "cefr": "B1",
        })
        self.assertEqual(response.status_code, 200, response.text)
        current = response.json()
        self.assertEqual(current["lesson"]["title"], "Food and travel")
        self.assertEqual(current["lesson"]["cefr"], "B1")
        self.assertEqual(current["lesson"]["type"], "Topic practice")
        self.assertNotIn(
            current["lesson"]["id"],
            [lesson["id"] for lesson in self.client.get("/api/curriculum").json()["lessons"]],
        )
        for invalid in [{"topic": " "}, {"topic": "Food", "cefr": "D3"}]:
            response = self.client.post("/api/topic-sessions", json={
                "request_id": str(uuid4()), "model": MODELS[0], **invalid,
            })
            self.assertEqual(response.status_code, 422)

    def test_adjustment_api_validates_input_and_replaces_opening(self):
        current = self.start()
        endpoint = f"/api/sessions/{current['id']}/messages/{current['messages'][0]['id']}/regenerate"
        response = self.client.post(endpoint, json={
            "request_id": str(uuid4()), "history_version": 0,
            "settings": {"difficulty": "easier", "guidance": "Use shorter questions."},
        })
        self.assertEqual(response.status_code, 200, response.text)
        adjusted = response.json()
        self.assertEqual(adjusted["history_version"], 1)
        self.assertEqual(adjusted["coach_settings"]["difficulty"], "easier")
        self.assertEqual(len(adjusted["messages"]), 1)
        invalid = self.client.post(
            f"/api/sessions/{current['id']}/messages/{adjusted['messages'][0]['id']}/regenerate",
            json={"request_id": str(uuid4()), "history_version": 1, "settings": {"difficulty": "unlimited"}},
        )
        self.assertEqual(invalid.status_code, 422)


if __name__ == "__main__":
    unittest.main()
