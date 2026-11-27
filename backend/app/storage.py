import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .progress import task_progress
from .schemas import Lesson, Session, SessionSummary, TaskProgress


class StorageConflict(Exception):
    pass


class Storage:
    def __init__(self, path: Path, owner_id: str | None = None, *, initialize: bool = True):
        self.path = path
        self.owner_id = owner_id
        if not initialize:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS sessions "
                "(id TEXT PRIMARY KEY, updated_at TEXT NOT NULL, payload TEXT NOT NULL, owner_id TEXT)"
            )
            columns = {row[1] for row in connection.execute("PRAGMA table_info(sessions)")}
            if "owner_id" not in columns:
                connection.execute("ALTER TABLE sessions ADD COLUMN owner_id TEXT")
            connection.execute("CREATE INDEX IF NOT EXISTS sessions_owner ON sessions(owner_id, updated_at)")

    def for_user(self, owner_id: str) -> "Storage":
        return Storage(self.path, owner_id, initialize=False)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def get(self, session_id: str) -> Session | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT payload FROM sessions WHERE id = ? AND owner_id IS ?",
                (session_id, self.owner_id),
            ).fetchone()
        return Session.model_validate_json(row[0]) if row else None

    def save(self, session: Session) -> None:
        with self.connect() as connection:
            result = connection.execute(
                "INSERT INTO sessions (id, updated_at, payload, owner_id) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "updated_at = excluded.updated_at, payload = excluded.payload "
                "WHERE sessions.owner_id IS excluded.owner_id",
                (session.id, session.updated_at, session.persisted(), self.owner_id),
            )
            if result.rowcount == 0:
                raise StorageConflict("This conversation ID is unavailable. Start again with a new request.")

    def summaries(self) -> list[SessionSummary]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM sessions WHERE owner_id IS ? ORDER BY updated_at DESC LIMIT 50",
                (self.owner_id,),
            ).fetchall()
        sessions = [Session.model_validate_json(row[0]) for row in rows]
        return [
            SessionSummary(
                id=s.id,
                title=s.lesson.title,
                model=s.model,
                updated_at=s.updated_at,
                status=s.status,
                achieved=len(s.achieved),
                objectives=len(s.lesson.objectives),
            )
            for s in sessions
        ]

    def delete(self, session_id: str) -> bool:
        with self.connect() as connection:
            result = connection.execute(
                "DELETE FROM sessions WHERE id = ? AND owner_id IS ?",
                (session_id, self.owner_id),
            )
        return result.rowcount > 0

    def task_progress(self, lessons: dict[str, Lesson]) -> dict[str, TaskProgress]:
        best = {key: task_progress(lesson, [], 0) for key, lesson in lessons.items()}
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT json_extract(payload, '$.lesson.id'), "
                "json_extract(payload, '$.achieved'), "
                "(SELECT COUNT(*) FROM json_each(s.payload, '$.attempts') "
                "WHERE json_extract(value, '$.accepted') = 1) "
                "FROM sessions AS s WHERE owner_id IS ?",
                (self.owner_id,),
            )
            for lesson_id, achieved, replies in rows:
                lesson = lessons.get(lesson_id)
                if lesson is None:
                    continue
                candidate = task_progress(lesson, json.loads(achieved or "[]"), replies)
                previous = best[lesson_id]
                if (candidate.complete, candidate.percent, candidate.goals_done, candidate.accepted_replies) > (
                    previous.complete, previous.percent, previous.goals_done, previous.accepted_replies,
                ):
                    best[lesson_id] = candidate
        return best
