"""Response models for the Audit Logs page (Phase 10)."""

from typing import Any

from pydantic import BaseModel

from schemas.system import UtcDatetime


class AuditEntryOut(BaseModel):
    id: int
    timestamp: UtcDatetime
    category: str
    action: str
    actor: str
    target: str
    severity: str
    details: dict[str, Any]
    # True when the entry has details this role may not read (leak investigations).
    details_hidden: bool
    prev_hash: str
    entry_hash: str


class AuditPage(BaseModel):
    items: list[AuditEntryOut]
    total: int
    has_more: bool
    categories: list[str]


class AuditChainOut(BaseModel):
    intact: bool
    checked: int
    total: int
    broken_at_id: int | None
