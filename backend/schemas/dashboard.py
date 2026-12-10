"""Response model for the Command Centre summary (real database aggregates only)."""

from datetime import datetime

from pydantic import BaseModel


class RegionCentres(BaseModel):
    region: str
    online: int
    offline: int


class CentreSummary(BaseModel):
    total: int
    online: int
    offline: int
    by_region: list[RegionCentres]


class TopicProgress(BaseModel):
    code: str
    name: str
    target: int
    total: int
    approved: int
    pending: int
    rejected: int
    easy: int
    medium: int
    hard: int


class QuestionSummary(BaseModel):
    target: int
    total: int
    approved: int
    pending: int
    rejected: int
    by_difficulty: dict[str, int]
    by_topic: list[TopicProgress]


class SetterProgress(BaseModel):
    code: str
    name: str
    institution: str
    quota: int
    submitted: int
    approved: int
    pending: int
    rejected: int


class TrusteeIdentity(BaseModel):
    code: str
    name: str
    designation: str


class DashboardSummary(BaseModel):
    generated_at: datetime
    centres: CentreSummary
    questions: QuestionSummary
    setters: list[SetterProgress]
    trustees: list[TrusteeIdentity]
    papers: int
    rules: dict[str, int]
