import gzip
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.import_french_resources import ROOT, extract_dictionary, write_gzip


class ResourceTests(unittest.TestCase):
    def test_dictionary_keeps_definitions_but_excludes_quoted_examples(self):
        entry = {
            "word": "maison", "lang_code": "fr", "pos": "noun",
            "senses": [{
                "glosses": ["house"],
                "examples": [
                    {"text": "Ma maison est ici.", "type": "example", "english": "My house is here."},
                    {"text": "A published quotation.", "type": "quote", "ref": "Some author"},
                    {"text": "Another attributed quotation.", "type": "example", "ref": "Some author"},
                ],
            }],
            "forms": [{"form": "maisons", "tags": ["plural"]}],
            "sounds": [{"ipa": "/mɛ.zɔ̃/", "mp3_url": "https://example.com/audio.mp3"}],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.gz"
            write_gzip(source, (json.dumps(entry) + "\n").encode())
            extract_dictionary(source, root, {"maison"}, set())
            with gzip.open(root / "wiktionary-common-fr.jsonl.gz", "rt", encoding="utf-8") as output:
                result = json.loads(output.readline())
        self.assertEqual(result["senses"][0]["examples"], [
            {"text": "Ma maison est ici.", "english": "My house is here."},
        ])
        self.assertEqual(result["forms"][0]["form"], "maisons")
        self.assertEqual(result["ipa"], ["/mɛ.zɔ̃/"])
        self.assertNotIn("mp3_url", result)
        self.assertEqual(result["source_url"], "https://en.wiktionary.org/wiki/maison#French")

    def test_explicit_plural_seeds_retain_base_word_links(self):
        entries = [
            {
                "word": word, "lang_code": "fr", "pos": "noun",
                "senses": [{"glosses": ["plural form"], "form_of": [{"word": base}]}],
            } for word, base in [("vacances", "vacance"), ("maisons", "maison")]
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.gz"
            write_gzip(source, "".join(json.dumps(entry) + "\n" for entry in entries).encode())
            extract_dictionary(source, root, {"vacances", "maisons"}, {"vacances"})
            with gzip.open(root / "wiktionary-common-fr.jsonl.gz", "rt", encoding="utf-8") as output:
                results = [json.loads(line) for line in output]
        self.assertEqual([entry["word"] for entry in results], ["vacances"])
        self.assertEqual(results[0]["senses"][0]["form_of"], [{"word": "vacance"}])

    def test_offline_snapshots_have_attribution_integrity_and_core_verb_forms(self):
        root = ROOT / "resources" / "french"
        manifest = json.loads((root / "sources.json").read_text(encoding="utf-8"))
        for filename, expected in manifest["files"].items():
            path = root.joinpath(*filename.split("/"))
            with path.open("rb") as source:
                self.assertEqual(hashlib.file_digest(source, "sha256").hexdigest(), expected["sha256"], filename)
        self.assertEqual(manifest["dictionary"]["missing_seed_words"], [])
        with gzip.open(root / "wiktionary-common-fr.jsonl.gz", "rt", encoding="utf-8") as source:
            entries = [json.loads(line) for line in source]
        for word, form in [("être", "suis"), ("avoir", "ai"), ("aller", "vais"), ("prendre", "pris")]:
            matches = [entry for entry in entries if entry["word"] == word and entry["pos"] == "verb"]
            self.assertTrue(matches, word)
            self.assertTrue(any(item.get("form") == form for entry in matches for item in entry["forms"]), word)
            self.assertTrue(all(entry["source_url"] for entry in matches))
        for word, base in [("vacances", "vacance"), ("espèces", "espèce")]:
            matches = [entry for entry in entries if entry["word"] == word]
            self.assertTrue(any(
                sense.get("form_of") == [{"word": base}]
                for entry in matches for sense in entry["senses"]
            ), word)
            self.assertTrue(any(entry["word"] == base for entry in entries), base)
