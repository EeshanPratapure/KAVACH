"""Request/response models for the Question Vault (Phase 3)."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from schemas.system import UtcDatetime
from utils.hashing import normalise_text

Difficulty = Literal["easy", "medium", "hard"]
Status = Literal["draft", "pending", "approved", "rejected"]
Source = Literal["manual", "ai", "ocr", "seed"]
DuplicateStatus = Literal["none", "suspected", "cleared"]


def _clean_options(options: list[str]) -> list[str]:
    cleaned = [o.strip() for o in options]
    if any(not o for o in cleaned):
        raise ValueError("All four options must be filled in.")
    if len({normalise_text(o) or o for o in cleaned}) != 4:
        raise ValueError("The four options must all be different.")
    return cleaned


class QuestionBase(BaseModel):
    text: str = Field(min_length=10, max_length=2000)
    subtopic: str = Field(default="", max_length=120)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_index: int = Field(ge=0, le=3)
    explanation: str = Field(default="", max_length=2000)
    difficulty: Difficulty
    topic_id: int
    setter_id: int

    @field_validator("text", "subtopic", "explanation")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("options")
    @classmethod
    def _options(cls, v: list[str]) -> list[str]:
        if any(len(o) > 300 for o in v):
            raise ValueError("Each option must be at most 300 characters.")
        return _clean_options(v)


class QuestionCreate(QuestionBase):
    # Saving never approves: a new question is a draft or goes straight to the review queue.
    status: Literal["draft", "pending"] = "draft"
    # AI questions are created only by the generate endpoint.
    source: Literal["manual", "ocr"] = "manual"
    source_detail: str = Field(default="", max_length=200)


class QuestionUpdate(BaseModel):
    text: str | None = Field(default=None, min_length=10, max_length=2000)
    subtopic: str | None = Field(default=None, max_length=120)
    options: list[str] | None = Field(default=None, min_length=4, max_length=4)
    correct_index: int | None = Field(default=None, ge=0, le=3)
    explanation: str | None = Field(default=None, max_length=2000)
    difficulty: Difficulty | None = None
    topic_id: int | None = None
    setter_id: int | None = None

    @field_validator("options")
    @classmethod
    def _options(cls, v: list[str] | None) -> list[str] | None:
        return None if v is None else _clean_options(v)


class BulkCreate(BaseModel):
    items: list[QuestionCreate] = Field(min_length=1, max_length=50)


class Ref(BaseModel):
    id: int
    code: str
    name: str


class DuplicateInfo(BaseModel):
    status: DuplicateStatus
    kind: Literal["exact", "similar"] | None = None
    of_id: int | None = None
    of_code: str | None = None
    score: int | None = None


class QuestionOut(BaseModel):
    id: int
    code: str
    text: str
    subtopic: str
    options: list[str]
    correct_index: int
    explanation: str
    difficulty: Difficulty
    status: Status
    source: Source
    source_detail: str
    topic: Ref
    setter: Ref
    duplicate: DuplicateInfo
    review_note: str
    created_at: UtcDatetime
    updated_at: UtcDatetime | None
    reviewed_at: UtcDatetime | None


class QuestionPage(BaseModel):
    items: list[QuestionOut]
    total: int
    page: int
    page_size: int


class QuestionStats(BaseModel):
    total: int
    draft: int
    pending: int
    approved: int
    rejected: int
    duplicates: int  # suspected duplicates awaiting review
    eligible_for_paper: int  # approved and not flagged
    by_source: dict[str, int]


class ReviewRequest(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)
    action: Literal["submit", "approve", "reject", "clear_duplicate"]
    note: str = Field(default="", max_length=500)


class ReviewSkip(BaseModel):
    id: int
    code: str | None
    reason: str


class ReviewResult(BaseModel):
    action: str
    updated: list[QuestionOut]
    skipped: list[ReviewSkip]


class BulkResult(BaseModel):
    created: list[QuestionOut]
    duplicates_flagged: int


class ScanResult(BaseModel):
    checked: int
    newly_flagged: int
    suspected_total: int


# ---------- AI generation ----------

class GenerateRequest(BaseModel):
    topic_id: int
    setter_id: int
    difficulty: Difficulty
    count: int = Field(ge=10, le=20)
    subtopic: str = Field(default="", max_length=120)
    instructions: str = Field(default="", max_length=500)


class GenerationRejected(BaseModel):
    index: int
    text: str
    reason: str


class GenerateResult(BaseModel):
    model: str
    requested: int
    created: list[QuestionOut]
    rejected: list[GenerationRejected]
    duplicates_flagged: int


class AiStatus(BaseModel):
    configured: bool
    model: str


# ---------- OCR ----------

class ParsedQuestion(BaseModel):
    text: str
    options: list[str]
    correct_index: int | None  # None when the answer key could not be read
    warnings: list[str]


class ParseRequest(BaseModel):
    text: str = Field(min_length=1, max_length=100_000)


class ParseResult(BaseModel):
    candidates: list[ParsedQuestion]


class OcrResult(BaseModel):
    filename: str
    sha256: str
    kind: Literal["pdf", "image"]
    pages: int
    method: str  # "pdf text layer" | "paddleocr" | "pdf text layer + paddleocr"
    text: str
    candidates: list[ParsedQuestion]
    warnings: list[str]


class OcrStatus(BaseModel):
    available: bool
    engine: str
    detail: str
    max_mb: int
    max_pdf_pages: int


# ---------- topics & setters ----------

class TopicOut(BaseModel):
    id: int
    code: str
    name: str
    description: str
    target: int
    submitted: int  # everything except drafts
    approved: int
    pending: int
    rejected: int
    draft: int
    easy: int
    medium: int
    hard: int


class TopicUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def _any(self):
        if self.name is None and self.description is None:
            raise ValueError("Nothing to update.")
        return self


class SetterOut(BaseModel):
    id: int
    code: str
    name: str
    institution: str
    quota: int
    primary_topic: Ref | None
    submitted: int
    approved: int
    pending: int
    rejected: int
    draft: int
    by_source: dict[str, int]
