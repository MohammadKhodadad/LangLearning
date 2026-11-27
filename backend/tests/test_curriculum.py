import csv
import gzip
import json
import unittest
from collections import defaultdict

from backend.app.curriculum import load_lessons
from backend.app.schemas import Session
from backend.tests.test_conversation import ROOT


class CurriculumTests(unittest.TestCase):
    def test_a2_has_three_distinct_practice_modes_in_all_25_levels(self):
        lessons = [lesson for lesson in load_lessons(ROOT / "curriculum").values()
                   if lesson.cefr == "A2" and lesson.category == "conversation"]
        levels = defaultdict(list)
        for lesson in lessons:
            levels[lesson.level].append(lesson)
        self.assertEqual(set(levels), set(range(26, 51)))
        self.assertEqual(len(lessons), 75)
        self.assertEqual(len({lesson.scenario for lesson in lessons}), 75)
        for group in levels.values():
            self.assertEqual({lesson.type for lesson in group}, {
                "Guided practice", "Scenario practice", "Transfer challenge",
            })
            self.assertEqual(len(group), 3)
            self.assertEqual(len({lesson.unit_title for lesson in group}), 1)
            for lesson in group:
                self.assertTrue(lesson.vocabulary and lesson.grammar and lesson.phrases)
                self.assertTrue(lesson.opening and lesson.source_urls)
                self.assertGreaterEqual(len(lesson.objectives), 3)
        challenges = [lesson for lesson in lessons if "Review checkpoint" in lesson.subtitle]
        self.assertEqual({lesson.level for lesson in challenges}, {30, 35, 40, 45, 50})
        self.assertTrue(all(len(lesson.objectives) >= 4 for lesson in challenges))

    def test_target_vocabulary_exists_in_the_local_lexical_reference(self):
        with gzip.open(ROOT / "resources" / "french" / "lexique-4.15.tsv.gz", "rt", encoding="utf-8-sig") as source:
            words = set()
            for row in csv.DictReader(source, delimiter="\t"):
                words.update((row["1_Mot"].casefold(), row["4_Lemme"].casefold()))
        targets = {
            item.word.casefold() for lesson in load_lessons(ROOT / "curriculum").values()
            if lesson.cefr == "A2" for item in lesson.vocabulary
        }
        self.assertEqual(targets - words, set())

    def test_old_saved_lessons_without_focus_fields_still_restore(self):
        lesson = json.loads((ROOT / "curriculum" / "fr" / "a1" / "introductions.json").read_text(encoding="utf-8"))[0]
        saved = json.dumps({
            "id": "legacy", "lesson": lesson, "model": "test-model",
            "created_at": "now", "updated_at": "now",
            "messages": [{"id": "opening", "role": "assistant", "text": "Bonjour !"}],
        })
        restored = Session.model_validate_json(saved)
        self.assertEqual(restored.messages[0].text, "Bonjour !")
        self.assertEqual(restored.lesson.id, lesson["id"])
        self.assertEqual(restored.lesson.vocabulary, [])
        self.assertEqual(restored.lesson.grammar, [])
        self.assertEqual(restored.lesson.category, "conversation")
        self.assertEqual(restored.lesson.minimum_replies, 3)
        self.assertIsNone(restored.lesson.image)

    def test_new_categories_are_only_a_small_starter_set(self):
        lessons = load_lessons(ROOT / "curriculum")
        added = [lesson for lesson in lessons.values() if lesson.category != "conversation"]
        self.assertEqual(len(added), 12)
        for level in (1, 26, 27, 28):
            tasks = [lesson for lesson in added if lesson.level == level]
            self.assertEqual({lesson.category for lesson in tasks}, {"qa", "explanation", "image-description"})
            self.assertEqual(len(tasks), 3)
            qa = next(lesson for lesson in tasks if lesson.category == "qa")
            self.assertEqual(qa.minimum_replies, 1)
            self.assertTrue(qa.single_answer)
            self.assertTrue(all(len(lesson.objectives) == 3 for lesson in tasks))
        self.assertEqual({lesson.level for lesson in added}, {1, 26, 27, 28})
