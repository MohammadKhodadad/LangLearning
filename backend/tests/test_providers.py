import base64
import hashlib
import json
import unittest

import httpx

from backend.app.providers import OpenAIProvider, ProviderError
from backend.app.schemas import Attempt, Message, Reply, Session
from backend.app.curriculum import load_lessons, topic_lesson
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
            return httpx.Response(200, json={"choices": [{"message": {"content": '{"text":"Bonjour ! Comment ça va ?"}'}}]})
        self.transport(handler)
        self.assertEqual(await self.provider.reply(self.session), "Bonjour ! Comment ça va ?")

    async def test_luna_uses_non_reasoning_structured_reply_and_feedback(self):
        self.session.model = "gpt-6-luna"
        calls = []

        def handler(request):
            body = json.loads(request.content)
            self.assertEqual(body["model"], "gpt-6-luna")
            self.assertEqual(body["reasoning_effort"], "none")
            self.assertTrue(body["response_format"]["json_schema"]["strict"])
            calls.append(body)
            result = {"text": "Bonjour ! Comment ça va ?"} if len(calls) == 1 else {
                "encouragement": "Your greeting is clear.", "corrected": "Bonjour.",
                "corrections": [], "demonstrated": [],
            }
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(result)}}]})

        self.transport(handler)
        self.assertEqual(await self.provider.reply(self.session), "Bonjour ! Comment ça va ?")
        self.assertFalse((await self.provider.feedback(self.session, "Bonjour.")).corrections)
        self.assertEqual(len(calls), 2)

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
            support_line = next(line for line in policy.splitlines() if line.startswith("Language support: "))
            support = json.loads(support_line.removeprefix("Language support: "))
            self.assertEqual(support, [item.model_dump() for item in self.session.lesson.recommendations])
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

    async def test_conversation_and_topic_feedback_offer_optional_level_matched_words(self):
        calls = []
        suggestions = [
            {"word": "parce que", "kind": "connector", "meaning": "because; give a reason",
             "example": "J'aime le café parce que c'est bon."},
            {"word": "souvent", "kind": "adverb", "meaning": "often",
             "example": "Je bois souvent du café."},
        ]
        text = "J'aime le café."

        def handler(request):
            body = json.loads(request.content)
            calls.append(body)
            instruction = body["messages"][-1]["content"]
            self.assertIn(f"learner's {self.session.lesson.cefr} level", instruction)
            self.assertIn("even if coaching preferences ask for harder language", instruction)
            self.assertIn("Offer them even when the response is already correct", instruction)
            self.assertIn("do not insert these suggestions into it", instruction)
            self.assertIn("suggestions", body["response_format"]["json_schema"]["schema"]["required"])
            self.assertGreater(body["max_completion_tokens"], 700)
            result = {"encouragement": "A clear preference.", "corrected": text,
                      "corrections": [], "demonstrated": [], "speaking": None,
                      "suggestions": suggestions}
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(result)}}]})

        self.transport(handler)
        self.session.coach_settings.difficulty = "harder"
        for lesson in (load_lessons(ROOT / "curriculum")["fr-a2-01-guided"],
                       topic_lesson("Coffee", "A1")):
            with self.subTest(lesson=lesson.id):
                self.session.lesson = lesson
                feedback = await self.provider.feedback(self.session, text)
                self.assertEqual([item.model_dump() for item in feedback.suggestions], suggestions)
                self.assertEqual(feedback.corrected, text)
                self.assertEqual(feedback.corrections, [])
                self.assertEqual(feedback.demonstrated, [])
                self.assertIsNone(feedback.speaking)
        self.assertEqual(len(calls), 2)

    async def test_grammar_check_is_required_before_praise_for_conversation_and_qa(self):
        for lesson_id in ("fr-a2-03-guided", "fr-a2-01-qa"):
            self.session.lesson = load_lessons(ROOT / "curriculum")[lesson_id]

            def handler(request):
                body = json.loads(request.content)
                policy = body["messages"][0]["content"]
                instruction = body["messages"][-1]["content"]
                self.assertIn("Clear meaning does not make incorrect grammar acceptable", policy)
                self.assertIn("not whether you flag it", policy)
                self.assertIn("Before praise or optional ideas, check every clause", instruction)
                self.assertIn("kind 'grammar'", instruction)
                self.assertIn("Never hide it", instruction)
                self.assertIn("Accept grammatical spoken French", instruction)
                self.assertIn("missing written accents", instruction)
                result = {
                    "encouragement": "Your preference is clear; adjust the relative clause.",
                    "corrected": "Je préfère un endroit qui est animé.",
                    "corrections": [{
                        "original": "quelque part ce qui est animé",
                        "corrected": "un endroit qui est animé",
                        "explanation": "Use a noun for the place and qui to describe it.",
                        "kind": "grammar",
                    }],
                    "demonstrated": [], "suggestions": [],
                }
                if self.session.lesson.single_answer:
                    result["speaking"] = {
                        "level_comparison": "Your preference is clear at A2; fix the relative clause.",
                        "strengths": "You expressed a preference.",
                        "next_steps": ["Use un endroit qui to describe the place."],
                        "upgrades": [], "connectors": [],
                    }
                return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(result)}}]})

            with self.subTest(lesson=lesson_id):
                await self.provider.close()
                self.transport(handler)
                feedback = await self.provider.feedback(
                    self.session, "Je préfère quelque part ce qui est animé.",
                )
                self.assertEqual(feedback.corrections[0].kind, "grammar")
                self.assertEqual(feedback.suggestions, [])

    async def test_too_many_feedback_suggestions_are_retried(self):
        calls = []
        item = {"word": "aussi", "kind": "adverb", "meaning": "also",
                "example": "J'aime aussi le thé."}

        def handler(request):
            calls.append(request)
            result = {"encouragement": "Clear.", "corrected": "J'aime le café.",
                      "corrections": [], "demonstrated": [],
                      "suggestions": [item] * (4 if len(calls) == 1 else 2)}
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(result)}}]})

        self.transport(handler)
        feedback = await self.provider.feedback(self.session, "J'aime le café.")
        self.assertEqual(len(feedback.suggestions), 2)
        self.assertEqual(len(calls), 2)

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
            content = '{"text":' if len(requests) == 1 else '{"text":"Bonjour ! Comment ça va ?"}'
            return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

        self.transport(handler)
        self.assertEqual(await self.provider.reply(self.session), "Bonjour ! Comment ça va ?")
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

    async def test_speech_pacing_is_consistent_for_streamed_and_buffered_audio(self):
        self.provider.speech_model = "gpt-4o-mini-tts"
        payloads = []

        def handler(request):
            payloads.append(json.loads(request.content))
            return httpx.Response(200, content=b"audio", headers={"content-type": "audio/mpeg"})

        self.transport(handler)
        text = "Bonjour. Qu'est-ce que tu proposes pour ce week-end ?"
        self.assertEqual(await self.provider.speech(text), b"audio")
        response = await self.provider.open_speech_stream(text)
        try:
            self.assertEqual(b"".join([chunk async for chunk in response.aiter_bytes()]), b"audio")
        finally:
            await response.aclose()
        self.assertEqual(payloads[0], payloads[1])
        self.assertEqual(payloads[0]["input"], text)
        self.assertEqual(payloads[0]["voice"], "coral")
        self.assertEqual(payloads[0]["response_format"], "mp3")
        self.assertEqual(payloads[0]["speed"], 1.0)
        self.assertTrue(payloads[0]["instructions"].strip())

    async def test_legacy_speech_models_do_not_receive_unsupported_instructions(self):
        payloads = []

        def handler(request):
            payloads.append(json.loads(request.content))
            return httpx.Response(200, content=b"audio")

        self.transport(handler)
        for model in ("tts-1", "tts-1-hd"):
            self.provider.speech_model = model
            await self.provider.speech("Bonjour.")
            response = await self.provider.open_speech_stream("Bonjour.")
            await response.aclose()
            self.assertEqual(payloads[-2], payloads[-1])
            self.assertEqual(payloads[-1]["model"], model)
            self.assertEqual(payloads[-1]["speed"], 1.0)
            self.assertNotIn("instructions", payloads[-1])

    async def test_photo_bytes_reach_both_reply_and_feedback(self):
        self.session.lesson = load_lessons(ROOT / "curriculum")["fr-a1-01-image"]
        calls = []

        def handler(request):
            body = json.loads(request.content)
            photo_messages = [message for message in body["messages"] if isinstance(message["content"], list)]
            self.assertEqual(len(photo_messages), 1)
            image_url = photo_messages[0]["content"][1]["image_url"]
            self.assertEqual(image_url["detail"], "low")
            data = base64.b64decode(image_url["url"].removeprefix("data:image/jpeg;base64,"))
            self.assertEqual(hashlib.sha256(data).hexdigest(), self.session.lesson.image.sha256)
            self.assertIn("Do not invent people", body["messages"][0]["content"])
            calls.append(body)
            result = {"text": "Qu'est-ce que tu vois ?"} if len(calls) == 1 else {
                "encouragement": "You named visible objects.", "corrected": "Il y a une tasse et une cuillère.",
                "corrections": [], "demonstrated": ["objects"],
            }
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(result)}}]})

        self.transport(handler)
        await self.provider.reply(self.session)
        await self.provider.feedback(self.session, "Il y a une tasse et une cuillère.")
        self.assertEqual(len(calls), 2)

    async def test_qa_continues_until_reply_minimum_even_when_goals_are_met(self):
        self.session.lesson = load_lessons(ROOT / "curriculum")["fr-a2-01-qa"].model_copy(
            update={"version": 1, "minimum_replies": 6},
        )
        self.session.achieved = [goal.id for goal in self.session.lesson.objectives]
        self.session.messages = [Message(id="learner", role="user", text="Je suis libre samedi.")]
        self.session.attempts = [
            Attempt(id=str(index), turn=index, original_text="Oui.", text="Oui.", accepted=True)
            for index in range(5)
        ]
        policies = []

        def handler(request):
            messages = json.loads(request.content)["messages"]
            policies.append(messages[0]["content"] + "\n" + messages[-1]["content"])
            text = "À quelle heure ?" if len(policies) == 1 else "Bravo, tu as terminé cette pratique !"
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"text": text})}}]})

        self.transport(handler)
        await self.provider.reply(self.session)
        self.assertIn("Task complete: False", policies[0])
        self.assertIn("minimum required: 6", policies[0])
        self.assertIn("The task is not complete yet", policies[0])
        self.session.attempts.append(Attempt(id="sixth", turn=5, original_text="Oui.", text="Oui.", accepted=True))
        await self.provider.reply(self.session)
        self.assertIn("Task complete: True", policies[1])
        self.assertIn("Accepted replies: 6", policies[1])
        self.assertIn("without asking a new question", policies[1])

    async def test_premature_closing_and_post_completion_questions_are_retried(self):
        for complete in (False, True):
            self.session.achieved = [goal.id for goal in self.session.lesson.objectives] if complete else []
            self.session.attempts = [
                Attempt(id=str(index), turn=index, original_text="Oui.", text="Oui.", accepted=True)
                for index in range(self.session.lesson.minimum_replies if complete else 0)
            ]
            self.session.messages = [Message(id="last", role="user", text="Oui.")]
            calls = []

            def handler(request):
                calls.append(json.loads(request.content))
                question = (len(calls) == 1) == complete
                text = "Et toi ?" if question else "Bravo, tu as terminé !"
                return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"text": text})}}]})

            await self.provider.close()
            self.transport(handler)
            reply = await self.provider.reply(self.session)
            self.assertEqual(reply.count("?"), 0 if complete else 1)
            self.assertEqual(len(calls), 2)

    async def test_extended_qa_requires_level_grounded_speaking_feedback(self):
        self.session.lesson = load_lessons(ROOT / "curriculum")["fr-a2-01-qa"]
        calls = []
        text = "Je propose un café samedi parce que nous sommes libres. " * 40
        review = {
            "level_comparison": "At A2, your simple sentences and parce que give a clear reason.",
            "strengths": "You give a plan and a reason.",
            "next_steps": ["Add an invitation with a time."],
            "upgrades": [{"original": "Je propose un café samedi", "improved": "On peut prendre un café samedi",
                          "explanation": "An optional simple invitation form."}],
            "connectors": [{"word": "d'abord", "meaning": "Use this to introduce your first idea."}],
        }

        def handler(request):
            body = json.loads(request.content)
            calls.append(body)
            result = {"encouragement": "A clear start.", "corrected": text,
                      "corrections": [], "demonstrated": ["activity", "reason"]}
            if len(calls) == 2:
                result["speaking"] = review
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(result)}}]})

        self.transport(handler)
        feedback = await self.provider.feedback(self.session, text)
        self.assertEqual(feedback.corrected, text)
        self.assertEqual(feedback.speaking.level_comparison, review["level_comparison"])
        self.assertEqual(len(calls), 2)
        self.assertIn("Speaking comparison target (A2)", calls[0]["messages"][0]["content"])
        self.assertIn("ONE question and ONE extended answer", calls[0]["messages"][0]["content"])
        self.assertIn("do not claim equivalence", calls[0]["messages"][0]["content"])
        self.assertIn("Do not assess pronunciation", calls[0]["messages"][0]["content"])
        self.assertGreater(calls[0]["max_completion_tokens"], 700)
        schema = calls[0]["response_format"]["json_schema"]["schema"]
        self.assertIn("speaking", schema["required"])


if __name__ == "__main__":
    unittest.main()
