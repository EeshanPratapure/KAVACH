"""Request/response models for exams, papers and centre variants (Phase 5).

Note what is NOT here: no model ever carries a variant's question/option mapping (Paper DNA).
"""

from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator

from schemas.questions import Ref
from schemas.system import UtcDatetime


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


class ExamFields(BaseModel):
    @field_validator("name", "instructions", check_fields=False)
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("exam_date", check_fields=False)
    @classmethod
    def _utc(cls, v):
        return _as_utc(v) if isinstance(v, datetime) else v


class ExamCreate(ExamFields):
    name: str = Field(min_length=3, max_length=200)
    exam_date: datetime
    duration_minutes: int = Field(ge=30, le=360)
    instructions: str = Field(default="", max_length=4000)
    topic_order: list[int] = Field(min_length=1, max_length=50)
    centre_ids: list[int] = Field(min_length=1, max_length=1000)


class ExamUpdate(ExamFields):
    name: str | None = Field(default=None, min_length=3, max_length=200)
    exam_date: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=30, le=360)
    instructions: str | None = Field(default=None, max_length=4000)
    topic_order: list[int] | None = Field(default=None, min_length=1, max_length=50)
    centre_ids: list[int] | None = Field(default=None, min_length=1, max_length=1000)


class CentreBrief(BaseModel):
    id: int
    code: str
    name: str
    city: str
    state: str
    region: str
    mode: str


class TopicSetup(BaseModel):
    id: int
    code: str
    name: str
    eligible: int
    easy: int
    medium: int
    hard: int
    setters: int


class Rules(BaseModel):
    questions: int
    topics: int
    per_topic: int
    per_difficulty: int
    max_per_setter: int


class ExamSetup(BaseModel):
    rules: Rules
    topics: list[TopicSetup]
    centres: list[CentreBrief]
    default_instructions: list[str]


class PaperSummary(BaseModel):
    id: int
    code: str
    status: str
    version: int
    sha256: str | None
    questions: int
    variants: int
    generated_by: str
    generated_at: UtcDatetime | None
    finalised_at: UtcDatetime | None
    approved_at: UtcDatetime | None = None


class ExamOut(BaseModel):
    id: int
    code: str
    name: str
    exam_date: UtcDatetime
    duration_minutes: int
    instructions: str
    topic_order: list[int]
    centre_ids: list[int]
    centres: int
    online: int
    offline: int
    created_by: str
    created_at: UtcDatetime
    updated_at: UtcDatetime | None
    paper: PaperSummary | None


class PaperItem(BaseModel):
    position: int
    question_id: int
    code: str
    text: str
    options: list[str]
    correct_index: int
    explanation: str
    difficulty: str
    topic: Ref
    setter: Ref


class Check(BaseModel):
    key: str
    label: str
    ok: bool
    detail: str


class Validation(BaseModel):
    valid: bool
    checks: list[Check]


class TopicDistribution(BaseModel):
    topic: Ref
    total: int
    easy: int
    medium: int
    hard: int


class SetterDistribution(BaseModel):
    setter: Ref
    count: int


class Distribution(BaseModel):
    topics: list[TopicDistribution]
    setters: list[SetterDistribution]
    difficulty: dict[str, int]


class PaperOut(PaperSummary):
    exam_id: int
    items: list[PaperItem]
    validation: Validation
    distribution: Distribution


class Candidate(BaseModel):
    question_id: int
    code: str
    text: str
    options: list[str]
    correct_index: int
    difficulty: str
    setter: Ref
    setter_in_paper: int


class ReplaceRequest(BaseModel):
    question_id: int | None = None  # None = pick the best eligible candidate automatically


class ReplaceResult(BaseModel):
    replaced: str
    with_code: str
    paper: PaperOut


class VariantOut(BaseModel):
    code: str
    centre: CentreBrief
    fingerprint: str
    created_at: UtcDatetime
