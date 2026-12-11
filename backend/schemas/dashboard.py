"""Response model for the Command Centre summary (real database aggregates only)."""

from datetime import datetime

from pydantic import BaseModel

from schemas.system import UtcDatetime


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
    # Approved questions that came from the synthetic seed script (marked approved without a human review).
    sample_approved: int = 0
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


# ---------- Command Centre live feed (Phase 10) ----------

class LatestExam(BaseModel):
    code: str
    name: str
    exam_date: UtcDatetime
    paper_code: str | None
    paper_status: str | None
    paper_sha256: str | None


class ActivityItem(BaseModel):
    id: int
    timestamp: UtcDatetime
    category: str
    action: str
    actor: str
    target: str
    severity: str
    entry_hash: str


class DashboardLive(BaseModel):
    latest_exam: LatestExam | None
    activity: list[ActivityItem]
    failed_logins_24h: int
    security_warnings_24h: int
    chain_intact: bool
    chain_checked: int
    offline_centres: int
    vaults_registered: int
