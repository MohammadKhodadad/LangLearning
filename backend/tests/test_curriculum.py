import csv
import gzip
import json
import unittest
from collections import defaultdict

from backend.app.curriculum import load_lessons
from backend.app.schemas import Session
from backend.app.support import load_support, recommendations_for
from backend.tests.test_conversation import ROOT


class CurriculumTests(unittest.TestCase):
    def test_a2_has_three_distinct_practice_modes_in_all_25_levels(self):
        original_ids = {
            lesson["id"] for lesson in json.loads(
                (ROOT / "curriculum" / "fr" / "a2" / "lessons.json").read_text(encoding="utf-8")
            )
        }
        lessons = [lesson for lesson in load_lessons(ROOT / "curriculum").values()
                   if lesson.id in original_ids]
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

    def test_vocabulary_expansion_adds_one_lesson_per_level_and_many_new_words(self):
        catalog = load_lessons(ROOT / "curriculum")
        raw = json.loads((ROOT / "curriculum" / "fr" / "a2" / "vocabulary-lessons.json").read_text(encoding="utf-8"))
        new_ids = {lesson["id"] for lesson in raw}
        self.assertEqual(len(raw), 25)
        self.assertEqual(len(new_ids), 25)
        self.assertEqual({lesson["level"] for lesson in raw}, set(range(26, 51)))
        words = {item.word.casefold() for lesson in catalog.values()
                 if lesson.cefr == "A2" for item in lesson.vocabulary}
        previous = {item.word.casefold() for lesson in catalog.values()
                    if lesson.cefr == "A2" and lesson.id not in new_ids for item in lesson.vocabulary}
        self.assertGreaterEqual(len(words), 750)
        self.assertGreaterEqual(len(words - previous), 450)
        verb_lemmas = {item["word"] for lesson in raw for item in lesson["vocabulary"][:5]}
        self.assertGreaterEqual(len(verb_lemmas), 100)
        with gzip.open(ROOT / "resources" / "french" / "lexique-4.15.tsv.gz", "rt", encoding="utf-8-sig") as source:
            verbs = {row["4_Lemme"] for row in csv.DictReader(source, delimiter="\t") if row["5_Cgram"] == "VER"}
        self.assertFalse(verb_lemmas - verbs)
        for lesson in raw:
            loaded = catalog[lesson["id"]]
            self.assertEqual(loaded.category, "conversation")
            self.assertEqual(loaded.type, "Vocabulary practice")
            self.assertEqual(loaded.minimum_replies, 5)
            self.assertGreaterEqual(len(lesson["vocabulary"]), 24)
            self.assertGreaterEqual(len(lesson["recommendations"]), 8)
            self.assertEqual(len(loaded.objectives), 3)
            self.assertTrue(loaded.grammar and loaded.phrases and loaded.source_urls)
            self.assertIn("Revisit a few words", loaded.scenario)
            self.assertIn("Do not recite all 24", loaded.scenario)
            self.assertIn("Accept valid synonyms", loaded.scenario)
            original = catalog[f"fr-a2-{loaded.level - 25:02d}-guided"]
            self.assertEqual(loaded.unit_title, original.unit_title)
        self.assertEqual(sum(lesson.cefr == "A2" and lesson.category == "conversation"
                             for lesson in catalog.values()), 100)

    def test_target_vocabulary_exists_in_the_local_lexical_reference(self):
        with gzip.open(ROOT / "resources" / "french" / "lexique-4.15.tsv.gz", "rt", encoding="utf-8-sig") as source:
            words = set()
            categories = defaultdict(set)
            for row in csv.DictReader(source, delimiter="\t"):
                words.update((row["1_Mot"].casefold(), row["4_Lemme"].casefold()))
                categories[row["1_Mot"].casefold()].add(row["5_Cgram"])
                categories[row["4_Lemme"].casefold()].add(row["5_Cgram"])
        targets = {
            item.word.casefold() for lesson in load_lessons(ROOT / "curriculum").values()
            if lesson.cefr == "A2" for item in lesson.vocabulary
        }
        self.assertEqual(targets - words, set())
        kinds = {"verb": "VER", "noun": "NOM", "adjective": "ADJ", "adverb": "ADV"}
        for lesson in load_lessons(ROOT / "curriculum").values():
            if lesson.cefr != "A2":
                continue
            for item in lesson.recommendations:
                if item.kind in kinds and " " not in item.word:
                    self.assertIn(kinds[item.kind], categories[item.word.casefold()], item.word)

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
        starter_ids = {
            lesson["id"]
            for band in ("a1", "a2")
            for lesson in json.loads((ROOT / "curriculum" / "fr" / band / "tasks.json").read_text(encoding="utf-8"))
        }
        added = [lesson for lesson in lessons.values() if lesson.id in starter_ids]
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

    def test_a2_enrichment_covers_each_level_and_feeds_the_lesson(self):
        lessons = load_lessons(ROOT / "curriculum")
        baseline = json.loads((ROOT / "curriculum" / "fr" / "a2" / "lessons.json").read_text(encoding="utf-8"))
        original_words = {item["word"] for lesson in baseline for item in lesson["vocabulary"]}
        enriched_words = {item.word for lesson in lessons.values() if lesson.cefr == "A2" for item in lesson.vocabulary}
        self.assertGreaterEqual(len(enriched_words - original_words), 120)
        for level in range(26, 51):
            pack = load_support()[("A2", level)]
            self.assertTrue(pack.grammar)
            self.assertTrue({"verb", "noun", "adjective", "adverb"}.issubset({item.kind for item in pack.recommendations}))
            lesson = next(lesson for lesson in lessons.values() if lesson.cefr == "A2" and lesson.level == level)
            self.assertTrue(set(pack.grammar).issubset(lesson.grammar))
            self.assertTrue(all(item in lesson.recommendations for item in pack.recommendations))
        invitations = recommendations_for(lessons["fr-a2-01-guided"])
        directions = recommendations_for(lessons["fr-a2-11-guided"])
        self.assertIn("souhaiter", {item.word for item in invitations})
        self.assertNotIn("souhaiter", {item.word for item in directions})
        self.assertIn("tourner", {item.word for item in directions})

    def test_new_gap_tasks_preserve_existing_ids_and_qas_single_answer_flow(self):
        lessons = load_lessons(ROOT / "curriculum")
        gaps = json.loads((ROOT / "curriculum" / "fr" / "a2" / "gap-tasks.json").read_text(encoding="utf-8"))
        self.assertEqual(len(gaps), 10)
        for raw in gaps:
            lesson = lessons[raw["id"]]
            self.assertTrue(lesson.recommendations and lesson.grammar and lesson.phrases)
            self.assertTrue(26 <= lesson.level <= 50)
            if lesson.category == "qa":
                self.assertTrue(lesson.single_answer)
                self.assertEqual(lesson.minimum_replies, 1)
            else:
                self.assertEqual(lesson.category, "explanation")
        self.assertTrue({36, 41, 42, 44, 46, 47, 49, 50}.issubset({lesson["level"] for lesson in gaps}))
