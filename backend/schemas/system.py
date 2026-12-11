"""Response models for the health and overview endpoints."""

from datetime import datetime, timezone
from typing import Annotated

from pydantic import AfterValidator, BaseModel


def _as_utc(value: datetime) -> datetime:
    # SQLite drops timezone info; every timestamp we store is UTC.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


UtcDatetime = Annotated[datetime, AfterValidator(_as_utc)]


class HealthResponse(BaseModel):
    status: str  # "ok" | "degraded"
    app: str
    version: str
    database: str  # "connected" | "error"
    time: datetime
    audit_chain_intact: bool
    # True when the API runs on the resettable demo workspace (DATA_DIR is set).
    demo_workspace: bool = False


class CountBreakdown(BaseModel):
    total: int
    online: int
    offline: int


class QuestionStats(BaseModel):
    total: int
    approved: int
    pending: int
    rejected: int
    by_difficulty: dict[str, int]


class TopicStat(BaseModel):
    code: str
    name: str
    total: int
    approved: int


class AuditEntryOut(BaseModel):
    id: int
    timestamp: UtcDatetime
    category: str
    action: str
    actor: str
    target: str
    severity: str
    entry_hash: str


class OverviewResponse(BaseModel):
    centres: CountBreakdown
    questions: QuestionStats
    topics: list[TopicStat]
    setters: int
    trustees: int
    papers: int
    audit_entries: int
    recent_audit: list[AuditEntryOut]
    rules: dict[str, int]
