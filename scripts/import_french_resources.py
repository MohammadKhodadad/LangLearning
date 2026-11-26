"""Import licensed offline reference snapshots, not published course lessons."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import shutil
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
LEXIQUE_URL = "https://www.lexique.org/databases/Lexique/Lexique415.zip"
DICTIONARY_URL = "https://kaikki.org/dictionary/French/kaikki.org-dictionary-French.jsonl.gz"
GRAMMAR = [
    "Adjectives", "Adverbs", "Articles", "Gender", "Negation", "Nouns",
    "Prepositions", "Pronouns", "Sentences", "Verbs", "Verbs/Auxiliary",
    "Verbs/Conjugations", "Verbs/Irregular conjugations", "Verbs/Past participle",
    "Tenses/Present indicative", "Tenses/Present perfect", "Tenses/Imperfect",
    "Tenses/Near future", "Tenses/Recent past", "Tenses/Future",
    "Tenses/Present conditional", "Moods/Imperative", "Moods/Subjunctive",
    "Tenses/Pluperfect of the indicative", "Tenses/Future anterior",
]
VOCABULARY = [
    "Animals", "Colors", "Countries", "Dates, time, and numbers", "Drink",
    "Family", "Food", "Fruit", "Hotel", "Phrases", "Vegetables",
]


def sha256(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def write_gzip(path: Path, content: bytes) -> None:
    with path.open("wb") as target:
        with gzip.GzipFile(filename="", mode="wb", fileobj=target, mtime=0) as compressed:
            compressed.write(content)


def extract_lexique(archive_path: Path, output: Path) -> tuple[dict, set[str]]:
    with zipfile.ZipFile(archive_path) as archive:
        content = archive.read("Lexique 415/Lexique4.15.txt")
        for source, target in [
            ("Lexique 415/CC.BY.SA.txt", "LICENSE-CC-BY-SA-4.0.txt"),
            ("Lexique 415/README-Lexique.txt", "lexique-upstream-readme.txt"),
            ("Lexique 415/Lexique4.pdf", "lexique-documentation.pdf"),
        ]:
            (output / target).write_bytes(archive.read(source))
    rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig")), delimiter="\t"))
    required = {"1_Mot", "4_Lemme", "5_Cgram", "9_InfoVER", "12_FreqLemme", "14_IsLem"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError("Unexpected Lexique table schema")
    write_gzip(output / "lexique-4.15.tsv.gz", content)
    frequencies: dict[str, float] = {}
    for row in rows:
        if row["14_IsLem"] == "1" and row["4_Lemme"]:
            lemma = row["4_Lemme"].casefold()
            frequencies[lemma] = max(frequencies.get(lemma, 0), float(row["12_FreqLemme"]))
    ranked = sorted(frequencies, key=lambda word: (-frequencies[word], word))
    return {
        "source_url": LEXIQUE_URL,
        "website": "https://www.lexique.org/",
        "source_sha256": sha256(archive_path),
        "attribution": "Boris New, Christophe Pallier and the Lexique contributors",
        "license": "CC-BY-SA-4.0",
        "license_url": LICENSE_URL,
        "modifications": "Original TSV bytes recompressed; spreadsheet and macOS metadata omitted.",
        "rows": len(rows),
        "unique_lemmas": len({row["4_Lemme"] for row in rows}),
        "path": "lexique-4.15.tsv.gz",
    }, set(ranked[:4000])


def extract_dictionary(archive_path: Path, output: Path, words: set[str], seeds: set[str]) -> dict:
    entries = []
    for line in gzip.open(archive_path, "rt", encoding="utf-8"):
        entry = json.loads(line)
        word = entry["word"]
        if entry.get("lang_code") != "fr" or word.casefold() not in words:
            continue
        if entry.get("pos") == "name":
            continue
        senses = []
        for sense in entry.get("senses", []):
            if not sense.get("glosses") or (sense.get("form_of") and word.casefold() not in seeds):
                continue
            item = {key: sense[key] for key in ("id", "glosses", "tags", "form_of") if key in sense}
            examples = [
                {"text": example["text"], **(
                    {"english": example["english"]} if "english" in example else {}
                )}
                for example in sense.get("examples", [])
                if example.get("type") == "example" and not example.get("ref")
                and example.get("text")
            ]
            if examples:
                item["examples"] = examples
            senses.append(item)
        if not senses:
            continue
        entries.append({
            "word": word, "pos": entry["pos"], "senses": senses,
            "forms": [
                {key: form[key] for key in ("form", "tags") if key in form}
                for form in entry.get("forms", [])
            ],
            "ipa": sorted({
                sound["ipa"] for sound in entry.get("sounds", []) if sound.get("ipa")
            }),
            "source_url": "https://en.wiktionary.org/wiki/" + urllib.parse.quote(word, safe="") + "#French",
        })
    if not entries:
        raise ValueError("No French dictionary entries matched the selection")
    entries.sort(key=lambda entry: (entry["word"].casefold(), entry["pos"], entry["word"]))
    content = "".join(json.dumps(entry, ensure_ascii=False) + "\n" for entry in entries)
    write_gzip(output / "wiktionary-common-fr.jsonl.gz", content.encode("utf-8"))
    return {
        "source_url": DICTIONARY_URL,
        "website": "https://kaikki.org/dictionary/French/",
        "source_sha256": sha256(archive_path),
        "attribution": "English Wiktionary contributors; extracted by Tatu Ylonen's Wiktextract/Kaikki.org",
        "license": "CC-BY-SA-4.0",
        "license_url": LICENSE_URL,
        "copyright_policy": "https://en.wiktionary.org/wiki/Wiktionary:Copyrights",
        "modifications": "Selected frequent lemmas and A2 seeds. Kept glosses, tags, forms, IPA and unreferenced usage examples marked as examples. Omitted quotations, audio, etymologies, categories, proper names and form-of-only senses except for explicit A2 seeds, whose base-word links are preserved.",
        "path": "wiktionary-common-fr.jsonl.gz",
        "entries": len(entries),
        "unique_words": len({entry["word"].casefold() for entry in entries}),
        "verb_entries": sum(entry["pos"] == "verb" for entry in entries),
        "examples": sum(len(sense.get("examples", [])) for entry in entries for sense in entry["senses"]),
        "selection": "Top 4000 Lexique lemmas by lemma frequency plus locally authored A2 seed words; not official CEFR labels.",
        "seed_words": len(seeds),
        "missing_seed_words": sorted(seeds - {entry["word"].casefold() for entry in entries}),
    }


def fetch_chapters(titles: list[str], output: Path) -> list[dict]:
    query = urllib.parse.urlencode({
        "action": "query", "titles": "|".join(titles), "prop": "revisions",
        "rvprop": "ids|content", "rvslots": "main", "redirects": "1", "format": "json",
    })
    request = urllib.request.Request(
        "https://en.wikibooks.org/w/api.php?" + query,
        headers={"User-Agent": "ParlonsLearningResources/1.0 (educational offline reference import)"},
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                data = json.load(response)
            break
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == 2:
                raise
            delay = int(error.headers.get("Retry-After", "30"))
            error.close()
            print(f"Wikibooks rate limit; waiting {delay} seconds before retrying.")
            time.sleep(delay)
    if "error" in data:
        raise ValueError(f"Wikibooks import failed: {data['error']}")
    chapters = []
    for page in sorted(data["query"]["pages"].values(), key=lambda page: page["title"]):
        title = page["title"]
        if "missing" in page or not page.get("revisions"):
            raise ValueError(f"Missing Wikibooks chapter: {title}")
        revision = page["revisions"][0]
        text = revision["slots"]["main"]["*"]
        if not text.strip() or text.lstrip().upper().startswith("#REDIRECT"):
            raise ValueError(f"Empty or unresolved chapter: {title}")
        filename = title.removeprefix("French/").lower().replace("/", "-").replace(" ", "-") + ".wiki"
        target = output / "wikibooks" / filename
        target.write_text(text, encoding="utf-8", newline="\n")
        chapters.append({
            "title": title, "revision_id": revision["revid"],
            "source_url": "https://en.wikibooks.org/wiki/" + urllib.parse.quote(title, safe="/"),
            "revision_url": f"https://en.wikibooks.org/w/index.php?oldid={revision['revid']}",
            "attribution": "Wikibooks contributors; authors available in the linked page history",
            "license": "CC-BY-SA-4.0", "license_url": LICENSE_URL,
            "modifications": "UTF-8 wikitext snapshot; no media downloaded and no template expansion.",
            "path": str(target.relative_to(output)).replace("\\", "/"),
        })
    return chapters


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lexique-archive", type=Path, required=True)
    parser.add_argument("--dictionary-archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "resources" / "french")
    args = parser.parse_args()
    seeds_path = ROOT / "resources" / "french" / "a2-seed-words.txt"
    seeds = {
        line.strip().casefold() for line in seeds_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="french-import-", dir=args.output.parent) as directory:
        staging = Path(directory)
        (staging / "wikibooks").mkdir()
        lexique, words = extract_lexique(args.lexique_archive, staging)
        dictionary = extract_dictionary(args.dictionary_archive, staging, words | seeds, seeds)
        titles = [f"French/Grammar/{topic}" for topic in GRAMMAR]
        titles += [f"French/Vocabulary/{topic}" for topic in VOCABULARY]
        chapters = fetch_chapters(titles, staging)
        files = {
            str(path.relative_to(staging)).replace("\\", "/"): {
                "sha256": sha256(path), "bytes": path.stat().st_size,
            } for path in sorted(staging.rglob("*")) if path.is_file()
        }
        manifest = {
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "purpose": "Offline reference material for original lessons, not educator-reviewed course content.",
            "lexique": lexique, "dictionary": dictionary, "wikibooks": chapters,
            "editorial_seed_sha256": sha256(seeds_path),
            "files": files,
        }
        (staging / "sources.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        args.output.mkdir(parents=True, exist_ok=True)
        for path in sorted(staging.rglob("*")):
            if path.is_file():
                target = args.output / path.relative_to(staging)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
    print(json.dumps({
        "lexique_rows": lexique["rows"], "dictionary_entries": dictionary["entries"],
        "dictionary_words": dictionary["unique_words"], "verb_entries": dictionary["verb_entries"],
        "examples": dictionary["examples"], "wikibooks_chapters": len(chapters),
        "stored_bytes": sum(item["bytes"] for item in files.values()),
    }, indent=2))


if __name__ == "__main__":
    main()
