from functools import lru_cache
from pathlib import Path

from pydantic import TypeAdapter

from .schemas import Lesson, Recommendation, SupportPack, VocabularyItem

SUPPORT_PATH = Path(__file__).resolve().parents[2] / "curriculum" / "support" / "fr.json"


@lru_cache(maxsize=1)
def load_support() -> dict[tuple[str, int | None], SupportPack]:
    packs = TypeAdapter(list[SupportPack]).validate_json(SUPPORT_PATH.read_text(encoding="utf-8"))
    result: dict[tuple[str, int | None], SupportPack] = {}
    for pack in packs:
        key = (pack.cefr, pack.level)
        if key in result:
            raise ValueError(f"Duplicate French support pack: {key}")
        words = [(item.kind, item.word.casefold()) for item in pack.recommendations]
        if len(set(words)) != len(words):
            raise ValueError(f"Duplicate recommendations in French support pack: {key}")
        result[key] = pack
    return result


def recommendations_for(lesson: Lesson) -> list[Recommendation]:
    packs = load_support()
    specific = None if lesson.type == "Topic practice" else packs.get((lesson.cefr, lesson.level))
    general = packs.get((lesson.cefr, None))
    items = [*lesson.recommendations, *(specific.recommendations if specific else []),
             *(general.recommendations if general else [])]
    seen: set[tuple[str, str]] = set()
    result = []
    for item in items:
        key = (item.kind, item.word.casefold())
        if key not in seen:
            result.append(item)
            seen.add(key)
    return result


def enrich_lesson(lesson: Lesson) -> Lesson:
    lesson.recommendations = recommendations_for(lesson)
    pack = load_support().get((lesson.cefr, lesson.level))
    if pack:
        lesson.grammar = list(dict.fromkeys([*lesson.grammar, *pack.grammar]))
    known = {item.word.casefold() for item in lesson.vocabulary}
    for item in lesson.recommendations:
        if item.kind in {"verb", "noun", "adjective", "adverb"} and " " not in item.word and item.word.casefold() not in known:
            lesson.vocabulary.append(VocabularyItem(word=item.word, meaning=item.meaning))
            known.add(item.word.casefold())
    return lesson
