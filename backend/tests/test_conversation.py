import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from unittest.mock import AsyncMock

from backend.app.conversation import Conversation, ConversationError
from backend.app.curriculum import load_lessons, topic_lesson
from backend.app.providers import ProviderError
from backend.app.schemas import CoachSettings, Feedback, Session
from backend.app.storage import Storage

ROOT = Path(__file__).resolve().parents[2]


class FakeProvider:
    def __init__(self):
        self.reply_count = 0
        self.fail_feedback = False
        self.fail_reply = False
        self.transcription_count = 0
        self.context: list[str] = []
        self.settings = CoachSettings()

    async def reply(self, session: Session) -> str:
        self.reply_count += 1
        if self.fail_reply:
            raise ProviderError("Test reply failure")
        self.context = [message.text for message in session.messages]
        self.settings = session.coach_settings.model_copy()
        return "Bonjour ! Comment tu t'appelles ?"

    async def feedback(self, session: Session, text: str) -> Feedback:
        if self.fail_feedback:
            raise ProviderError("Test feedback failure")
        return Feedback(
            encouragement="A friendly introduction!",
            corrected=text,
            corrections=[],
            demonstrated=["name" if any(o.id == "name" for o in session.lesson.objectives) else session.lesson.objectives[0].id],
        )

    async def transcribe(self, audio: bytes, content_type: str) -> str:
        self.transcription_count += 1
        return "Bonjour, je m'appelle Jo."


class ConversationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.storage = Storage(Path(self.temp.name) / "test.sqlite3")
        self.provider = FakeProvider()
        self.engine = Conversation(self.storage, self.provider)
        self.lesson = load_lessons(ROOT / "curriculum")["fr-a1-01-guided"]
        self.session = await self.engine.start(str(uuid4()), self.lesson, "test-model")

    async def asyncTearDown(self):
        self.temp.cleanup()

    async def submit(self, text: str = "Bonjour, je m'appelle Jo.") -> Session:
        return await self.engine.submit(self.session.id, str(uuid4()), 0, text=text)

    async def test_single_answer_qa_finishes_without_followup_and_redo_reopens_same_question(self):
        lesson = load_lessons(ROOT / "curriculum")["fr-a2-01-qa"]
        session = await self.engine.start(str(uuid4()), lesson, "test")
        question = session.messages[0].text
        text = "Je propose un café samedi parce que nous sommes libres. " * 40
        pending = await self.engine.submit(session.id, str(uuid4()), 0, text=text)
        replies_before = self.provider.reply_count
        accepted = await self.engine.advance(session.id, pending.attempts[-1].id, str(uuid4()))
        self.assertEqual(accepted.status, "finished")
        self.assertEqual(accepted.turn, 1)
        self.assertEqual(len(accepted.messages), 2)
        self.assertEqual(self.provider.reply_count, replies_before)
        with self.assertRaises(ConversationError):
            await self.engine.submit(session.id, str(uuid4()), 1, text="Encore.")
        reopened = await self.engine.rewrite(
            session.id, accepted.messages[-1].id, str(uuid4()), 0, "redo",
        )
        self.assertEqual(reopened.status, "active")
        self.assertEqual(reopened.turn, 0)
        self.assertEqual(reopened.messages[0].text, question)
        self.assertEqual(reopened.achieved, [])

    async def test_long_answers_are_allowed_only_for_single_answer_qa(self):
        text = "Bonjour. " * 200
        with self.assertRaises(ConversationError) as error:
            await self.submit(text)
        self.assertEqual(error.exception.status, 422)
        lesson = load_lessons(ROOT / "curriculum")["fr-a2-01-qa"]
        session = await self.engine.start(str(uuid4()), lesson, "test")
        await self.engine.submit(session.id, str(uuid4()), 0, text=text)
        self.provider.transcribe = AsyncMock(return_value=text)
        await self.engine.submit(session.id, str(uuid4()), 0, audio=b"audio", content_type="audio/webm")
        with self.assertRaises(ConversationError):
            await self.engine.submit(self.session.id, str(uuid4()), 0, audio=b"audio", content_type="audio/webm")

    async def test_retry_does_not_advance_and_only_accepted_attempt_enters_context(self):
        first = await self.submit("Je appelle Jo.")
        second = await self.submit()
        self.assertEqual(second.turn, 0)
        self.assertEqual(len(second.messages), 1)
        self.assertEqual(self.provider.reply_count, 1)
        accepted = second.attempts[-1]
        advanced = await self.engine.advance(second.id, accepted.id, str(uuid4()))
        self.assertEqual(advanced.turn, 1)
        self.assertEqual(len(advanced.messages), 3)
        self.assertNotIn(first.attempts[0].text, self.provider.context)
        self.assertIn(accepted.text, self.provider.context)
        self.assertFalse(advanced.attempts[0].accepted)
        self.assertTrue(advanced.attempts[1].accepted)

    async def test_optional_suggestions_survive_retry_and_restore_without_awarding_goals(self):
        feedback = Feedback.model_validate({
            "encouragement": "Clear.", "corrected": "Bonjour.", "corrections": [],
            "demonstrated": [], "suggestions": [
                {"word": "aussi", "kind": "adverb", "meaning": "also",
                 "example": "J'aime aussi le café."},
            ],
        })
        self.provider.feedback = AsyncMock(side_effect=[
            feedback, feedback.model_copy(update={"suggestions": []}),
        ])
        first = await self.submit("Bonjour.")
        retried = await self.submit("Bonjour, je m'appelle Jo.")
        restored = self.engine.get(retried.id)
        self.assertEqual(restored.attempts[0].feedback.suggestions, feedback.suggestions)
        self.assertEqual(restored.attempts[1].feedback.suggestions, [])
        self.assertEqual(restored.achieved, [])
        self.assertEqual(restored.turn, 0)
        legacy = first.model_dump()
        del legacy["attempts"][0]["feedback"]["suggestions"]
        self.assertEqual(Session.model_validate(legacy).attempts[0].feedback.suggestions, [])

    async def test_continue_is_idempotent_after_database_reload(self):
        submitted = await self.submit()
        request_id = str(uuid4())
        first = await self.engine.advance(submitted.id, submitted.attempts[0].id, request_id)
        reloaded = Conversation(self.storage, self.provider)
        second = await reloaded.advance(submitted.id, submitted.attempts[0].id, request_id)
        self.assertEqual(len(first.messages), len(second.messages))
        self.assertEqual(self.provider.reply_count, 2)
        self.assertEqual(second.achieved, ["name"])

    async def test_failed_feedback_preserves_transcript_and_does_not_retranscribe(self):
        self.provider.fail_feedback = True
        attempt_id = str(uuid4())
        with self.assertRaises(ProviderError):
            await self.engine.submit(
                self.session.id, attempt_id, 0, audio=b"test", content_type="audio/webm",
            )
        stored = self.engine.get(self.session.id)
        self.assertEqual(stored.attempts[0].text, "Bonjour, je m'appelle Jo.")
        self.assertIsNone(stored.attempts[0].feedback)
        with self.assertRaises(ConversationError):
            await self.engine.advance(stored.id, attempt_id, str(uuid4()))
        self.provider.fail_feedback = False
        retried = await self.engine.submit(
            stored.id, attempt_id, 0, audio=b"test", content_type="audio/webm",
        )
        self.assertIsNotNone(retried.attempts[0].feedback)
        self.assertEqual(self.provider.transcription_count, 1)

    async def test_failed_reply_does_not_accept_attempt_or_advance(self):
        submitted = await self.submit()
        self.provider.fail_reply = True
        with self.assertRaises(ProviderError):
            await self.engine.advance(submitted.id, submitted.attempts[0].id, str(uuid4()))
        stored = self.engine.get(submitted.id)
        self.assertEqual(stored.turn, 0)
        self.assertEqual(stored.messages, submitted.messages)
        self.assertFalse(stored.attempts[0].accepted)
        self.assertEqual(stored.achieved, [])

    async def test_edit_invalidates_feedback_even_when_reevaluation_fails(self):
        submitted = await self.submit()
        self.provider.fail_feedback = True
        with self.assertRaises(ProviderError):
            await self.engine.evaluate(submitted.id, submitted.attempts[0].id, "Je m'appelle Lee.")
        attempt = self.engine.get(submitted.id).attempts[0]
        self.assertTrue(attempt.edited)
        self.assertEqual(attempt.text, "Je m'appelle Lee.")
        self.assertEqual(attempt.original_text, "Bonjour, je m'appelle Jo.")
        self.assertIsNone(attempt.feedback)

    async def test_cannot_continue_older_retry_or_submit_stale_turn(self):
        old = await self.submit("Je appelle Jo.")
        latest = await self.submit()
        with self.assertRaises(ConversationError):
            await self.engine.advance(old.id, old.attempts[0].id, str(uuid4()))
        advanced = await self.engine.advance(latest.id, latest.attempts[-1].id, str(uuid4()))
        with self.assertRaises(ConversationError):
            await self.engine.submit(advanced.id, str(uuid4()), 0, text="stale")

    async def test_model_and_lesson_version_survive_restore(self):
        stored = Conversation(self.storage, self.provider).get(self.session.id)
        self.assertEqual(stored.model, "test-model")
        self.assertEqual(stored.lesson.version, self.lesson.version)
        repeated = await self.engine.start(self.session.id, self.lesson, "test-model")
        self.assertEqual(repeated.id, stored.id)
        self.assertEqual(self.provider.reply_count, 1)
        with self.assertRaises(ConversationError):
            await self.engine.start(self.session.id, self.lesson, "another-model")

    async def test_finished_session_rejects_new_attempts_and_can_be_deleted(self):
        await self.engine.finish(self.session.id)
        with self.assertRaises(ConversationError):
            await self.submit()
        await self.engine.delete(self.session.id)
        with self.assertRaises(ConversationError) as error:
            self.engine.get(self.session.id)
        self.assertEqual(error.exception.status, 404)

    async def test_request_id_cannot_be_reused_for_different_text(self):
        submitted = await self.submit()
        with self.assertRaises(ConversationError):
            await self.engine.submit(
                submitted.id, submitted.attempts[0].id, 0, text="Different response",
            )

    async def test_completion_without_accepted_response_does_not_award_objectives(self):
        await self.submit()
        finished = await self.engine.finish(self.session.id)
        self.assertEqual(finished.achieved, [])
        self.assertEqual(self.storage.summaries()[0].achieved, 0)

    async def conversation_with_two_turns(self) -> Session:
        submitted = await self.submit()
        advanced = await self.engine.advance(submitted.id, submitted.attempts[-1].id, str(uuid4()))
        submitted = await self.engine.submit(advanced.id, str(uuid4()), 1, text="Et toi ?")
        return await self.engine.advance(submitted.id, submitted.attempts[-1].id, str(uuid4()))

    async def test_editing_old_response_removes_future_and_recalculates_progress(self):
        original = await self.conversation_with_two_turns()
        edited = await self.engine.rewrite(
            original.id, original.messages[1].id, str(uuid4()), 0, "edit",
            text="Je m'appelle Lee.",
        )
        self.assertEqual(len(edited.messages), 1)
        self.assertEqual(edited.turn, 0)
        self.assertEqual(edited.history_version, 1)
        self.assertEqual(edited.achieved, [])
        self.assertEqual(len(edited.attempts), 1)
        self.assertFalse(edited.attempts[0].accepted)
        self.assertEqual(edited.attempts[0].text, "Je m'appelle Lee.")
        self.assertIsNotNone(edited.attempts[0].feedback)
        self.assertNotEqual(edited.attempts[0].id, original.attempts[0].id)
        advanced = await self.engine.advance(edited.id, edited.attempts[0].id, str(uuid4()))
        self.assertEqual(advanced.achieved, ["name"])
        self.assertEqual(self.provider.context, [original.messages[0].text, "Je m'appelle Lee."])

    async def test_redo_reopens_finished_practice_and_rejects_stale_submissions(self):
        original = await self.conversation_with_two_turns()
        await self.engine.finish(original.id)
        redone = await self.engine.rewrite(
            original.id, original.messages[1].id, str(uuid4()), 0, "redo",
        )
        self.assertEqual(redone.status, "active")
        self.assertEqual(redone.turn, 0)
        self.assertEqual(redone.attempts, [])
        with self.assertRaises(ConversationError):
            await self.engine.submit(redone.id, str(uuid4()), 0, text="Stale response", history_version=0)
        submitted = await self.engine.submit(
            redone.id, str(uuid4()), 0, text="Fresh response", history_version=1,
        )
        self.assertEqual(len(submitted.attempts), 1)

    async def test_regeneration_preserves_prior_turn_and_preferences_apply_forward(self):
        original = await self.conversation_with_two_turns()
        settings = CoachSettings(difficulty="easier", guidance="Ask about food.")
        request_id = str(uuid4())
        regenerated = await self.engine.rewrite(
            original.id, original.messages[2].id, request_id, 0, "regenerate",
            settings=settings,
        )
        self.assertEqual(regenerated.turn, 1)
        self.assertEqual(len(regenerated.messages), 3)
        self.assertEqual(len(regenerated.attempts), 1)
        self.assertEqual(regenerated.achieved, ["name"])
        self.assertNotEqual(regenerated.messages[2].id, original.messages[2].id)
        self.assertEqual(self.provider.settings, settings)
        self.assertEqual(regenerated.messages[2].coach_settings, settings)
        restored = self.engine.get(regenerated.id)
        self.assertEqual(restored.coach_settings, settings)
        replay = await self.engine.rewrite(
            original.id, original.messages[2].id, request_id, 0, "regenerate",
            settings=settings,
        )
        self.assertEqual(replay.messages, regenerated.messages)
        submitted = await self.engine.submit(
            original.id, str(uuid4()), 1, text="Du pain.", history_version=1,
        )
        await self.engine.advance(original.id, submitted.attempts[-1].id, str(uuid4()))
        self.assertEqual(self.provider.settings, settings)

    async def test_regenerating_opening_resets_objectives_and_drops_all_attempts(self):
        original = await self.conversation_with_two_turns()
        regenerated = await self.engine.rewrite(
            original.id, original.messages[0].id, str(uuid4()), 0, "regenerate",
            settings=CoachSettings(difficulty="harder"),
        )
        self.assertEqual(regenerated.turn, 0)
        self.assertEqual(len(regenerated.messages), 1)
        self.assertEqual(regenerated.achieved, [])
        self.assertEqual(regenerated.attempts, [])

    async def test_rewrite_preserves_retry_history_before_the_selected_message(self):
        first = await self.submit("An earlier attempt")
        second = await self.submit("A better attempt")
        advanced = await self.engine.advance(second.id, second.attempts[-1].id, str(uuid4()))
        regenerated = await self.engine.rewrite(
            advanced.id, advanced.messages[-1].id, str(uuid4()), 0, "regenerate",
            settings=CoachSettings(difficulty="easier"),
        )
        self.assertEqual(
            [attempt.id for attempt in regenerated.attempts],
            [first.attempts[0].id, second.attempts[1].id],
        )
        self.assertFalse(regenerated.attempts[0].accepted)
        self.assertEqual(regenerated.achieved, ["name"])

    async def test_failed_adjustment_keeps_original_conversation_intact(self):
        original = await self.conversation_with_two_turns()
        self.provider.fail_reply = True
        with self.assertRaises(ProviderError):
            await self.engine.rewrite(
                original.id, original.messages[0].id, str(uuid4()), 0, "regenerate",
                settings=CoachSettings(difficulty="easier"),
            )
        self.assertEqual(self.engine.get(original.id), original)
        self.provider.fail_feedback = True
        with self.assertRaises(ProviderError):
            await self.engine.rewrite(
                original.id, original.messages[1].id, str(uuid4()), 0, "edit", text="New text",
            )
        self.assertEqual(self.engine.get(original.id), original)

    async def test_rewrite_rejects_stale_versions_and_wrong_speaker(self):
        original = await self.conversation_with_two_turns()
        for operation, index, options in [
            ("redo", 0, {}),
            ("edit", 0, {"text": "Bonjour"}),
            ("regenerate", 1, {"settings": CoachSettings()}),
        ]:
            with self.assertRaises(ConversationError):
                await self.engine.rewrite(
                    original.id, original.messages[index].id, str(uuid4()), 0, operation,
                    **options,
                )
        await self.engine.rewrite(original.id, original.messages[1].id, str(uuid4()), 0, "redo")
        with self.assertRaises(ConversationError):
            await self.engine.rewrite(
                original.id, original.messages[0].id, str(uuid4()), 0, "regenerate",
                settings=CoachSettings(),
            )

    async def test_topic_start_is_repeatable_and_keeps_model_and_level(self):
        lesson = topic_lesson("I want to talk about travel", "B1")
        request_id = str(uuid4())
        first = await self.engine.start(request_id, lesson, "test-model")
        repeated = await self.engine.start(request_id, lesson, "test-model")
        self.assertEqual(first.messages, repeated.messages)
        self.assertEqual(first.lesson.cefr, "B1")
        self.assertEqual(first.lesson.type, "Topic practice")
        with self.assertRaises(ConversationError):
            await self.engine.start(request_id, topic_lesson("A different topic", "B1"), "test-model")


if __name__ == "__main__":
    unittest.main()
