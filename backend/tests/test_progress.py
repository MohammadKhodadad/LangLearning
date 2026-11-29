import json
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from backend.app.conversation import Conversation
from backend.app.curriculum import load_lessons
from backend.app.images import IMAGE_ROOT, image_bytes, load_images
from backend.app.progress import task_progress
from backend.app.schemas import Attempt, Session
from backend.app.storage import Storage
from backend.tests.test_conversation import FakeProvider, ROOT


class TaskProgressTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Storage(Path(self.temp.name) / "progress.sqlite3")
        self.storage = self.database.for_user("alice")
        self.lessons = load_lessons(ROOT / "curriculum")
        self.lesson = self.lessons["fr-a2-01-qa"].model_copy(update={"version": 1, "minimum_replies": 6})
        self.lessons[self.lesson.id] = self.lesson
        self.goals = [goal.id for goal in self.lesson.objectives]

    def tearDown(self):
        self.temp.cleanup()

    def practice(self, replies, goals, *, updated_at="2026", finished=False):
        return Session(
            id=str(uuid4()), lesson=self.lesson, model="test", created_at="now",
            updated_at=updated_at, turn=replies, achieved=goals,
            status="finished" if finished else "active",
            attempts=[Attempt(id=str(uuid4()), turn=index, original_text="Oui.", text="Oui.", accepted=True)
                      for index in range(replies)],
        )

    def progress(self):
        return self.storage.task_progress(self.lessons)[self.lesson.id]

    def test_completion_requires_every_goal_and_the_exact_reply_minimum(self):
        below = task_progress(self.lesson, self.goals, 5)
        self.assertFalse(below.complete)
        self.assertEqual(below.percent, 91)
        complete = task_progress(self.lesson, self.goals, 6)
        self.assertTrue(complete.complete)
        self.assertEqual(complete.percent, 100)
        missing_goal = task_progress(self.lesson, self.goals[:2], 20)
        self.assertFalse(missing_goal.complete)
        self.assertEqual(missing_goal.percent, 83)

    def test_single_answer_qa_needs_all_goals_in_the_accepted_answer(self):
        lesson = self.lesson.model_copy(update={"version": 2, "minimum_replies": 1})
        self.assertFalse(task_progress(lesson, self.goals, 0).complete)
        self.assertFalse(task_progress(lesson, self.goals[:2], 1).complete)
        self.assertTrue(task_progress(lesson, self.goals, 1).complete)

    def test_new_vocabulary_practice_requires_five_replies_without_replacing_old_progress(self):
        vocabulary = self.lessons["fr-a2-01-vocabulary"]
        goals = [goal.id for goal in vocabulary.objectives]
        self.assertFalse(task_progress(vocabulary, goals, 4).complete)
        self.assertTrue(task_progress(vocabulary, goals, 5).complete)
        original = self.lessons["fr-a2-01-guided"]
        practice = self.practice(3, [goal.id for goal in original.objectives])
        practice.lesson = original
        self.storage.save(practice)
        progress = self.storage.task_progress(self.lessons)
        self.assertTrue(progress[original.id].complete)
        self.assertEqual(progress[vocabulary.id].percent, 0)

    def test_best_single_practice_does_not_combine_disjoint_goals(self):
        self.storage.save(self.practice(6, self.goals[:1]))
        self.storage.save(self.practice(6, self.goals[1:]))
        progress = self.progress()
        self.assertFalse(progress.complete)
        self.assertEqual(progress.goals_done, 2)
        self.assertEqual(progress.percent, 83)

    def test_all_history_counts_and_progress_is_private(self):
        self.database.for_user("bob").save(self.practice(6, self.goals))
        self.database.save(self.practice(6, self.goals))
        self.assertEqual(self.progress().percent, 0)
        oldest = self.practice(6, self.goals, updated_at="2000")
        self.storage.save(oldest)
        for index in range(51):
            recent = self.practice(0, [], updated_at=f"2026-{index:03}")
            recent.lesson = self.lessons["fr-a1-01-guided"]
            self.storage.save(recent)
        self.assertNotIn(oldest.id, [item.id for item in self.storage.summaries()])
        self.assertTrue(self.progress().complete)
        self.storage.delete(oldest.id)
        self.assertEqual(self.progress().percent, 0)
        self.assertTrue(self.database.for_user("bob").task_progress(self.lessons)[self.lesson.id].complete)

    def test_retries_and_early_finish_do_not_complete_a_task(self):
        practice = self.practice(0, [], finished=True)
        practice.attempts = [
            Attempt(id=str(uuid4()), turn=0, original_text="Oui.", text="Oui.")
            for _ in range(10)
        ]
        self.storage.save(practice)
        self.assertEqual(self.progress().accepted_replies, 0)
        self.assertEqual(self.progress().percent, 0)
        self.assertFalse(self.progress().complete)

    def test_local_photos_have_verified_cc0_sources_and_matching_bytes(self):
        manifest = json.loads((IMAGE_ROOT / "sources.json").read_text(encoding="utf-8"))
        used = {lesson.image.id for lesson in self.lessons.values() if lesson.image}
        self.assertEqual(used, set(load_images()))
        for image in load_images().values():
            metadata = manifest["sources"][image.id]["metadata"]
            self.assertEqual(metadata["LicenseShortName"]["value"], "CC0")
            self.assertEqual(metadata["AttributionRequired"]["value"], "false")
            self.assertEqual(metadata["Restrictions"]["value"], "")
            self.assertIn("Own work", metadata["Credit"]["value"])
            self.assertLess(len(image_bytes(image)), 1_000_000)


class MutationProgressTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_continue_counts_and_rewrites_remove_future_progress(self):
        with tempfile.TemporaryDirectory() as temp:
            storage = Storage(Path(temp) / "progress.sqlite3").for_user("alice")
            engine = Conversation(storage, FakeProvider())
            lessons = load_lessons(ROOT / "curriculum")
            lesson = lessons["fr-a1-01-guided"]
            session = await engine.start(str(uuid4()), lesson, "test")
            await engine.submit(session.id, str(uuid4()), 0, text="Je appelle Jo.")
            pending = await engine.submit(session.id, str(uuid4()), 0, text="Je m'appelle Jo.")
            self.assertEqual(storage.task_progress(lessons)[lesson.id].percent, 0)
            request_id = str(uuid4())
            accepted = await engine.advance(session.id, pending.attempts[-1].id, request_id)
            await engine.advance(session.id, pending.attempts[-1].id, request_id)
            progress = storage.task_progress(lessons)[lesson.id]
            self.assertEqual(progress.accepted_replies, 1)
            self.assertEqual(progress.goals_done, 1)
            self.assertEqual(progress.percent, 33)
            await engine.rewrite(session.id, accepted.messages[1].id, str(uuid4()), 0, "redo")
            self.assertEqual(storage.task_progress(lessons)[lesson.id].percent, 0)


if __name__ == "__main__":
    unittest.main()
