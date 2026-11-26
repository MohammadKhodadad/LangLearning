import json
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

CEFR = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
TopicText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
ResponseText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Objective(StrictModel):
    id: str
    description: str


class VocabularyItem(StrictModel):
    word: str = Field(min_length=1)
    meaning: str = Field(min_length=1)


class Lesson(StrictModel):
    id: str
    version: int
    level: int
    cefr: str
    title: str
    subtitle: str
    type: str
    scenario: str
    opening: str
    objectives: list[Objective]
    phrases: list[str]
    source_urls: list[str]
    review_status: str
    unit_title: str = ""
    vocabulary: list[VocabularyItem] = Field(default_factory=list)
    grammar: list[str] = Field(default_factory=list)


class Correction(StrictModel):
    original: str
    corrected: str
    explanation: str
    kind: Literal["grammar", "vocabulary", "optional"]


class Feedback(StrictModel):
    encouragement: str = Field(max_length=400)
    corrected: str = Field(max_length=1500)
    corrections: list[Correction] = Field(max_length=2)
    demonstrated: list[str]


class Reply(StrictModel):
    text: str = Field(min_length=1, max_length=1500)

    @field_validator("text")
    @classmethod
    def one_question(cls, value: str) -> str:
        if value.count("?") > 1:
            raise ValueError("Ask at most one question per conversation turn.")
        return value


class CoachSettings(StrictModel):
    difficulty: Literal["easier", "lesson", "harder"] = "lesson"
    guidance: str = Field(default="", max_length=500)


class Message(StrictModel):
    id: str
    role: Literal["assistant", "user"]
    text: str
    attempt_id: str | None = None
    coach_settings: CoachSettings | None = None


class Attempt(StrictModel):
    id: str
    turn: int
    original_text: str
    text: str
    edited: bool = False
    feedback: Feedback | None = None
    accepted: bool = False


class Receipt(StrictModel):
    operation: str
    target: str


class Session(StrictModel):
    id: str
    lesson: Lesson
    model: str
    created_at: str
    updated_at: str
    status: Literal["active", "finished"] = "active"
    turn: int = 0
    messages: list[Message] = Field(default_factory=list)
    attempts: list[Attempt] = Field(default_factory=list)
    achieved: list[str] = Field(default_factory=list)
    history_version: int = 0
    coach_settings: CoachSettings = Field(default_factory=CoachSettings)
    receipts: dict[str, Receipt] = Field(default_factory=dict, exclude=True)

    def persisted(self) -> str:
        payload = self.model_dump()
        payload["receipts"] = {
            key: value.model_dump() for key, value in self.receipts.items()
        }
        return json.dumps(payload, ensure_ascii=False)


class StartRequest(StrictModel):
    request_id: UUID
    lesson_id: str
    model: str


class TopicStartRequest(StrictModel):
    request_id: UUID
    topic: TopicText
    model: str
    cefr: CEFR = "A1"


class TextAttemptRequest(StrictModel):
    request_id: UUID
    turn: int = Field(ge=0)
    text: str = Field(min_length=1, max_length=1500)
    history_version: int = Field(default=0, ge=0)


class EditRequest(StrictModel):
    text: str = Field(min_length=1, max_length=1500)


class ContinueRequest(StrictModel):
    request_id: UUID
    attempt_id: UUID


class RewriteRequest(StrictModel):
    request_id: UUID
    history_version: int = Field(ge=0)


class ReviseMessageRequest(RewriteRequest):
    text: ResponseText


class RegenerateRequest(RewriteRequest):
    settings: CoachSettings


class SessionSummary(StrictModel):
    id: str
    title: str
    model: str
    updated_at: str
    status: str
    achieved: int
    objectives: int
