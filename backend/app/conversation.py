import asyncio
import json
from datetime import datetime, timezone
from typing import Protocol
from uuid import uuid4

from .schemas import Attempt, CoachSettings, Feedback, Lesson, Message, Receipt, Session
from .storage import Storage


class ConversationError(Exception):
    def __init__(self, detail: str, status: int = 409):
        self.detail = detail
        self.status = status


class Provider(Protocol):
    async def reply(self, session: Session) -> str: ...
    async def feedback(self, session: Session, text: str) -> Feedback: ...
    async def transcribe(self, audio: bytes, content_type: str) -> str: ...


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Conversation:
    def __init__(
        self, storage: Storage, provider: Provider, lock: asyncio.Lock | None = None,
    ):
        self.storage = storage
        self.provider = provider
        self.lock = lock if lock is not None else asyncio.Lock()

    def get(self, session_id: str) -> Session:
        session = self.storage.get(session_id)
        if session is None:
            raise ConversationError("This conversation could not be found.", 404)
        return session

    def save(self, session: Session) -> Session:
        session.updated_at = now()
        self.storage.save(session)
        return session

    @staticmethod
    def active(session: Session) -> None:
        if session.status != "active":
            raise ConversationError("This lesson has ended. Start a new practice to continue.")

    @staticmethod
    def validate_text(session: Session, text: str) -> None:
        if not text.strip():
            raise ConversationError("Please record or write a response.", 422)
        if len(text) > session.lesson.response_limit:
            raise ConversationError(
                f"This response exceeds {session.lesson.response_limit} characters. Please shorten it.", 422,
            )

    @staticmethod
    def attempt(session: Session, attempt_id: str) -> Attempt:
        found = next((a for a in session.attempts if a.id == attempt_id), None)
        if found is None:
            raise ConversationError("This response could not be found.", 404)
        return found

    @staticmethod
    def current(session: Session, attempt: Attempt) -> None:
        Conversation.active(session)
        current = [a for a in session.attempts if a.turn == session.turn]
        if attempt.turn != session.turn or not current or current[-1].id != attempt.id:
            raise ConversationError("This response is no longer current. Reload the conversation.")

    async def start(self, request_id: str, lesson: Lesson, model: str) -> Session:
        async with self.lock:
            existing = self.storage.get(request_id)
            if existing:
                if existing.lesson.id != lesson.id or existing.model != model:
                    raise ConversationError("This request ID was already used for a different lesson or model.")
                return existing
            session = Session(
                id=request_id, lesson=lesson, model=model,
                created_at=now(), updated_at=now(),
            )
            text = await self.provider.reply(session)
            session.messages.append(Message(
                id=str(uuid4()), role="assistant", text=text,
                coach_settings=session.coach_settings.model_copy(),
            ))
            return self.save(session)

    async def submit(
        self, session_id: str, request_id: str, turn: int,
        text: str | None = None, audio: bytes | None = None, content_type: str = "",
        history_version: int = 0,
    ) -> Session:
        async with self.lock:
            session = self.get(session_id)
            self.active(session)
            if history_version != session.history_version:
                raise ConversationError("This conversation was revised. Reload before sending another response.")
            existing = next((a for a in session.attempts if a.id == request_id), None)
            if existing:
                if existing.turn != turn or (text is not None and existing.original_text != text):
                    raise ConversationError("This request ID belongs to another response.")
                if existing.feedback is not None:
                    return session
                self.current(session, existing)
                attempt = existing
            else:
                if request_id in session.receipts:
                    raise ConversationError("This request ID has already been used.")
                if turn != session.turn:
                    raise ConversationError("The conversation advanced. Reload before sending another response.")
                if len(session.attempts) >= 100:
                    raise ConversationError("This practice has reached its response limit. Finish and start a new lesson.")
                if audio is not None:
                    text = await self.provider.transcribe(audio, content_type)
                if text is None or not text.strip():
                    raise ConversationError("Please record or write a response.", 422)
                self.validate_text(session, text)
                attempt = Attempt(
                    id=request_id, turn=turn, original_text=text, text=text,
                )
                session.attempts.append(attempt)
                self.save(session)
            attempt.feedback = await self.provider.feedback(session, attempt.text)
            return self.save(session)

    async def evaluate(
        self, session_id: str, attempt_id: str, text: str | None = None
    ) -> Session:
        async with self.lock:
            session = self.get(session_id)
            attempt = self.attempt(session, attempt_id)
            self.current(session, attempt)
            if text is not None:
                self.validate_text(session, text)
                attempt.text = text.strip()
                attempt.edited = True
                attempt.feedback = None
                self.save(session)
            if attempt.feedback is None:
                attempt.feedback = await self.provider.feedback(session, attempt.text)
                self.save(session)
            return session

    async def advance(
        self, session_id: str, attempt_id: str, request_id: str
    ) -> Session:
        async with self.lock:
            session = self.get(session_id)
            receipt = session.receipts.get(request_id)
            if receipt:
                if receipt.operation != "continue" or receipt.target != attempt_id:
                    raise ConversationError("This request ID belongs to another action.")
                return session
            if any(a.id == request_id for a in session.attempts):
                raise ConversationError("This request ID belongs to a response.")
            attempt = self.attempt(session, attempt_id)
            self.current(session, attempt)
            if attempt.feedback is None:
                raise ConversationError("Wait for feedback before continuing.")
            attempt.accepted = True
            session.messages.append(Message(
                id=str(uuid4()), role="user", text=attempt.text, attempt_id=attempt.id,
            ))
            session.achieved = list(dict.fromkeys(
                session.achieved + attempt.feedback.demonstrated
            ))
            if session.lesson.single_answer:
                session.status = "finished"
            else:
                reply = await self.provider.reply(session)
                session.messages.append(Message(
                    id=str(uuid4()), role="assistant", text=reply,
                    coach_settings=session.coach_settings.model_copy(),
                ))
            session.turn += 1
            session.receipts[request_id] = Receipt(operation="continue", target=attempt_id)
            return self.save(session)

    @staticmethod
    def rewind(session: Session, index: int) -> None:
        session.messages = session.messages[:index]
        session.turn = sum(message.role == "user" for message in session.messages)
        session.attempts = [
            attempt for attempt in session.attempts
            if attempt.turn < session.turn
        ]
        session.achieved = list(dict.fromkeys(
            objective
            for attempt in session.attempts if attempt.accepted and attempt.feedback
            for objective in attempt.feedback.demonstrated
        ))
        last_coach = next(
            (message for message in reversed(session.messages) if message.role == "assistant"), None,
        )
        session.coach_settings = (
            last_coach.coach_settings.model_copy()
            if last_coach and last_coach.coach_settings else CoachSettings()
        )
        session.status = "active"

    async def rewrite(
        self, session_id: str, message_id: str, request_id: str,
        history_version: int, operation: str,
        *, text: str | None = None, settings: CoachSettings | None = None,
    ) -> Session:
        signature = json.dumps({
            "message_id": message_id, "history_version": history_version,
            "text": text, "settings": settings.model_dump() if settings else None,
        }, sort_keys=True)
        async with self.lock:
            session = self.get(session_id)
            receipt = session.receipts.get(request_id)
            if receipt:
                if receipt.operation != operation or receipt.target != signature:
                    raise ConversationError("This request ID belongs to another action.")
                return session
            if history_version != session.history_version:
                raise ConversationError("This conversation changed. Reload before replacing its messages.")
            if any(attempt.id == request_id for attempt in session.attempts):
                raise ConversationError("This request ID belongs to a response.")
            index = next(
                (i for i, message in enumerate(session.messages) if message.id == message_id), None,
            )
            if index is None:
                raise ConversationError("This message no longer exists. Reload the conversation.", 404)
            target = session.messages[index]
            if operation in {"edit", "redo"} and target.role != "user":
                raise ConversationError("Only your own responses can be edited or re-recorded.", 422)
            if operation == "regenerate" and target.role != "assistant":
                raise ConversationError("Choose a coach message to adjust.", 422)
            if operation not in {"edit", "redo", "regenerate"}:
                raise ConversationError("Unknown conversation adjustment.", 422)
            if operation == "edit" and (text is None or not text.strip()):
                raise ConversationError("Write a replacement response first.", 422)
            if operation == "edit" and text is not None:
                self.validate_text(session, text)
            if operation == "regenerate" and settings is None:
                raise ConversationError("Choose how the coach should adjust.", 422)

            self.rewind(session, index)
            if operation == "edit":
                assert text is not None
                attempt = Attempt(
                    id=str(uuid4()), turn=session.turn, original_text=text, text=text,
                    edited=True,
                )
                attempt.feedback = await self.provider.feedback(session, text)
                session.attempts.append(attempt)
            elif operation == "regenerate":
                assert settings is not None
                session.coach_settings = settings
                reply = await self.provider.reply(session)
                session.messages.append(Message(
                    id=str(uuid4()), role="assistant", text=reply,
                    coach_settings=settings.model_copy(),
                ))
            session.history_version += 1
            session.receipts = {
                request_id: Receipt(operation=operation, target=signature),
            }
            return self.save(session)

    async def finish(self, session_id: str) -> Session:
        async with self.lock:
            session = self.get(session_id)
            session.status = "finished"
            return self.save(session)

    async def delete(self, session_id: str) -> None:
        async with self.lock:
            if not self.storage.delete(session_id):
                raise ConversationError("This conversation could not be found.", 404)
