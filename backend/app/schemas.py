import json
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

CEFR = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
TopicText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
ResponseText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Objective(StrictModel):
    id: str
    description: str


class VocabularyItem(StrictModel):
    word: str = Field(min_length=1)
    meaning: str = Field(min_length=1)


class Recommendation(VocabularyItem):
    kind: Literal["verb", "noun", "adjective", "adverb", "connector", "expression"]
    example: str = Field(min_length=1)


class SupportPack(StrictModel):
    cefr: CEFR
    level: int | None
    recommendations: list[Recommendation] = Field(min_length=1)
    grammar: list[str] = Field(default_factory=list)


class LessonImage(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    filename: str = Field(pattern=r"^[a-z0-9-]+\.jpg$")
    alt: str = Field(min_length=1)
    author: str = Field(min_length=1)
    source_url: str
    license: Literal["CC0-1.0"]
    license_url: str
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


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
    category: Literal["conversation", "qa", "explanation", "image-description"] = "conversation"
    minimum_replies: int = Field(default=3, ge=1, le=30)
    image: LessonImage | None = None
    recommendations: list[Recommendation] = Field(default_factory=list)

    @property
    def single_answer(self) -> bool:
        return self.category == "qa" and self.version >= 2

    @property
    def response_limit(self) -> int:
        return 6000 if self.single_answer else 1500

    @model_validator(mode="after")
    def require_task_image(self) -> "Lesson":
        if (self.category == "image-description") != (self.image is not None):
            raise ValueError("Only image-description tasks must have a photo.")
        return self


class TaskProgress(StrictModel):
    lesson_id: str
    goals_done: int
    goals_total: int
    accepted_replies: int
    minimum_replies: int
    percent: int
    complete: bool


class Correction(StrictModel):
    original: str
    corrected: str
    explanation: str
    kind: Literal["grammar", "vocabulary", "optional"]


class SpeakingUpgrade(StrictModel):
    original: str = Field(max_length=400)
    improved: str = Field(max_length=500)
    explanation: str = Field(max_length=400)


class SpeakingReview(StrictModel):
    level_comparison: str = Field(min_length=1, max_length=900)
    strengths: str = Field(min_length=1, max_length=600)
    next_steps: list[str] = Field(min_length=1, max_length=3)
    upgrades: list[SpeakingUpgrade] = Field(max_length=3)
    connectors: list[VocabularyItem] = Field(max_length=4)


class Feedback(StrictModel):
    encouragement: str = Field(max_length=400)
    corrected: str = Field(max_length=6000)
    corrections: list[Correction] = Field(max_length=2)
    demonstrated: list[str]
    speaking: SpeakingReview | None = None
    suggestions: list[Recommendation] = Field(default_factory=list, max_length=3)


class ExtendedFeedback(Feedback):
    speaking: SpeakingReview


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
    text: str = Field(min_length=1, max_length=6000)
    history_version: int = Field(default=0, ge=0)


class EditRequest(StrictModel):
    text: str = Field(min_length=1, max_length=6000)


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
