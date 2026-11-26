import json
import unittest

import httpx

from backend.app.providers import OpenAIProvider, ProviderError
from backend.app.schemas import Reply, Session
from backend.app.curriculum import load_lessons
from backend.tests.test_conversation import ROOT


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.provider = OpenAIProvider("test-key", "transcribe", "speech", "coral")
        await self.provider.client.aclose()
        self.session = Session(
            id="test", lesson=load_lessons(ROOT / "curriculum")["fr-a1-01-guided"],
            model="chosen-model", created_at="now", updated_at="now",
        )

    async def asyncTearDown(self):
        await self.provider.close()

    def transport(self, handler):
        self.provider.client = httpx.AsyncClient(
            base_url="https://test.invalid/", transport=httpx.MockTransport(handler),
        )

    async def test_selected_model_is_used_and_structured_output_is_validated(self):
        def handler(request):
            body = json.loads(request.content)
            self.assertEqual(body["model"], "chosen-model")
            self.assertEqual(body["response_format"]["type"], "json_schema")
            self.assertTrue(body["response_format"]["json_schema"]["strict"])
            return httpx.Response(200, json={"choices": [{"message": {"content": '{"text":"Bonjour !"}'}}]})
        self.transport(handler)
        self.assertEqual(await self.provider.reply(self.session), "Bonjour !")

    async def test_a2_language_targets_reach_reply_and_feedback_prompts(self):
        self.session.lesson = load_lessons(ROOT / "curriculum")["fr-a2-07-guided"]
        calls = []

        def handler(request):
            body = json.loads(request.content)
            policy = body["messages"][0]["content"]
            lesson_line = next(line for line in policy.splitlines() if line.startswith("Lesson: "))
            lesson = json.loads(lesson_line.removeprefix("Lesson: "))
            self.assertEqual(lesson["cefr"], "A2")
            self.assertEqual(lesson["grammar"], self.session.lesson.grammar)
            self.assertEqual(lesson["phrase_examples"], self.session.lesson.phrases)
            self.assertEqual(lesson["vocabulary"], [item.model_dump() for item in self.session.lesson.vocabulary])
            calls.append(body)
            result = {"text": "Où es-tu allé ce week-end ?"} if len(calls) == 1 else {
                "encouragement": "You described where you went.", "corrected": "Je suis allé au marché.",
                "corrections": [], "demonstrated": ["goal-1"],
            }
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(result)}}]})

        self.transport(handler)
        await self.provider.reply(self.session)
        feedback = await self.provider.feedback(self.session, "Je suis allé au marché.")
        self.assertEqual(feedback.demonstrated, ["goal-1"])
        self.assertEqual(len(calls), 2)

    async def test_invalid_model_output_and_unknown_objectives_are_rejected(self):
        self.transport(lambda request: httpx.Response(
            200, json={"choices": [{"message": {"content": '{"text":""}'}}]},
        ))
        with self.assertRaises(ProviderError):
            await self.provider.structured(self.session, "reply", Reply)
        await self.provider.close()
        self.transport(lambda request: httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps({
                "encouragement": "Good", "corrected": "Bonjour",
                "corrections": [], "demonstrated": ["invented-objective"],
            })}}]},
        ))
        with self.assertRaises(ProviderError):
            await self.provider.feedback(self.session, "Bonjour")

    async def test_provider_errors_do_not_expose_raw_response_or_key(self):
        self.transport(lambda request: httpx.Response(401, text="sensitive provider detail"))
        with self.assertRaises(ProviderError) as error:
            await self.provider.reply(self.session)
        self.assertNotIn("sensitive provider detail", str(error.exception))
        self.assertNotIn("test-key", str(error.exception))

    async def test_malformed_output_is_retried_once(self):
        requests = []

        def handler(request):
            requests.append(request)
            content = '{"text":' if len(requests) == 1 else '{"text":"Bonjour !"}'
            return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

        self.transport(handler)
        self.assertEqual(await self.provider.reply(self.session), "Bonjour !")
        self.assertEqual(len(requests), 2)

    async def test_multiple_questions_are_retried_as_one_coach_turn(self):
        calls = []

        def handler(request):
            body = json.loads(request.content)
            calls.append(body)
            text = "Où es-tu allé ? Quand es-tu rentré ?" if len(calls) == 1 else "Où es-tu allé ?"
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"text": text})}}]})

        self.transport(handler)
        self.assertEqual(await self.provider.reply(self.session), "Où es-tu allé ?")
        self.assertEqual(len(calls), 2)
        self.assertIn("at most one question", calls[1]["messages"][-1]["content"])

    async def test_truncated_output_is_not_accepted(self):
        calls = []

        def handler(request):
            calls.append(request)
            return httpx.Response(200, json={"choices": [{
                "finish_reason": "length", "message": {"content": '{"text":"Bonjour !"}'},
            }]})

        self.transport(handler)
        with self.assertRaises(ProviderError):
            await self.provider.reply(self.session)
        self.assertEqual(len(calls), 2)

    async def test_speech_can_stream_without_buffering(self):
        def handler(request):
            body = json.loads(request.content)
            self.assertEqual(body["input"], "Bonjour")
            return httpx.Response(200, content=b"audio", headers={"content-type": "audio/mpeg"})

        self.transport(handler)
        response = await self.provider.open_speech_stream("Bonjour")
        try:
            self.assertEqual(b"".join([chunk async for chunk in response.aiter_bytes()]), b"audio")
        finally:
            await response.aclose()


if __name__ == "__main__":
    unittest.main()
