"""Audit Logs (Phase 10): browse and verify the hash-chained audit log.

Read-only. `audit.read` = Super Admin and Audit Officer. Entries about leak investigations ("forensics")
are listed for both, but their details are shown only to users who may investigate (the Audit Officer),
so a case's title or evidence hashes never reach another role through this page.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from database import get_db
from models import AuditLog, User
from schemas.audit import AuditChainOut, AuditEntryOut, AuditPage
from services.audit import verify_chain
from services.auth import require

router = APIRouter(prefix="/api/audit", tags=["audit"])

RESTRICTED_DETAILS = {"forensics": "forensics.investigate"}
PAGE_MAX = 100


def _entry(e: AuditLog, held: set[str]) -> AuditEntryOut:
    needed = RESTRICTED_DETAILS.get(e.category)
    hidden = bool(needed and needed not in held)
    return AuditEntryOut(id=e.id, timestamp=e.timestamp, category=e.category, action=e.action, actor=e.actor,
                         target=e.target, severity=e.severity, details={} if hidden else (e.details or {}),
                         details_hidden=hidden, prev_hash=e.prev_hash, entry_hash=e.entry_hash)


@router.get("/events", response_model=AuditPage)
def list_events(
    category: str | None = Query(default=None, max_length=24),
    severity: str | None = Query(default=None, pattern="^(info|warning|critical)$"),
    q: str | None = Query(default=None, max_length=120),
    before_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=PAGE_MAX),
    db: Session = Depends(get_db),
    user: User = Depends(require("audit.read")),
) -> AuditPage:
    """Newest first. Page with `before_id` (the last id of the previous page)."""
    conds = []
    if category:
        conds.append(AuditLog.category == category)
    if severity:
        conds.append(AuditLog.severity == severity)
    if q and q.strip():
        like = f"%{q.strip()}%"
        conds.append(or_(AuditLog.action.ilike(like), AuditLog.actor.ilike(like), AuditLog.target.ilike(like)))
    total = db.scalar(select(func.count(AuditLog.id)).where(*conds)) or 0
    stmt = select(AuditLog).where(*conds)
    if before_id:
        stmt = stmt.where(AuditLog.id < before_id)
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).limit(limit + 1)).all()
    held = set(user.permission_codes)
    categories = sorted(c for (c,) in db.execute(select(AuditLog.category).distinct()).all())
    return AuditPage(items=[_entry(e, held) for e in rows[:limit]], total=total, has_more=len(rows) > limit,
                     categories=categories)


@router.get("/verify", response_model=AuditChainOut)
def verify(db: Session = Depends(get_db), _user: User = Depends(require("audit.read"))) -> AuditChainOut:
    """Recompute every entry's hash from the first one. Any edited, removed or reordered entry breaks it."""
    result = verify_chain(db)
    total = db.scalar(select(func.count(AuditLog.id))) or 0
    return AuditChainOut(intact=result["intact"], checked=result["checked"], total=total,
                         broken_at_id=result["broken_at_id"])
