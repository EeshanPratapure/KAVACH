"""Health check and system overview endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select, text
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models import AuditLog, Centre, Paper, Question, Setter, Topic, Trustee, User
from schemas.system import (
    AuditEntryOut,
    CountBreakdown,
    HealthResponse,
    OverviewResponse,
    QuestionStats,
    TopicStat,
)
from services.audit import verify_chain
from services.auth import require
from utils.constants import rules_dict

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health(db: Session = Depends(get_db)) -> HealthResponse:
    try:
        db.execute(text("SELECT 1"))
        db_status = "connected"
        chain_ok = verify_chain(db)["intact"]
    except Exception:  # noqa: BLE001 — report any DB failure as degraded health
        db_status, chain_ok = "error", False
    return HealthResponse(
        status="ok" if db_status == "connected" and chain_ok else "degraded",
        app=settings.app_name,
        version=settings.app_version,
        database=db_status,
        time=datetime.now(timezone.utc),
        audit_chain_intact=chain_ok,
        demo_workspace=bool(settings.data_dir),
    )


@router.get("/system/overview", response_model=OverviewResponse)
def overview(db: Session = Depends(get_db), _user: User = Depends(require("system.read"))) -> OverviewResponse:
    count = lambda model: db.scalar(select(func.count(model.id))) or 0  # noqa: E731

    online = db.scalar(select(func.count(Centre.id)).where(Centre.mode == "online")) or 0
    total_centres = count(Centre)

    status_rows = dict(db.execute(select(Question.status, func.count()).group_by(Question.status)).all())
    diff_rows = dict(db.execute(select(Question.difficulty, func.count()).group_by(Question.difficulty)).all())

    topic_rows = db.execute(
        select(
            Topic.code,
            Topic.name,
            func.count(Question.id),
            func.sum(case((Question.status == "approved", 1), else_=0)),
        )
        .join(Question, Question.topic_id == Topic.id, isouter=True)
        .group_by(Topic.id)
        .order_by(Topic.id)
    ).all()

    recent = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(6)).all()

    return OverviewResponse(
        centres=CountBreakdown(total=total_centres, online=online, offline=total_centres - online),
        questions=QuestionStats(
            total=count(Question),
            approved=status_rows.get("approved", 0),
            pending=status_rows.get("pending", 0),
            rejected=status_rows.get("rejected", 0),
            by_difficulty={d: diff_rows.get(d, 0) for d in ("easy", "medium", "hard")},
        ),
        topics=[TopicStat(code=c, name=n, total=t or 0, approved=a or 0) for c, n, t, a in topic_rows],
        setters=count(Setter),
        trustees=count(Trustee),
        papers=count(Paper),
        audit_entries=count(AuditLog),
        recent_audit=[AuditEntryOut.model_validate(e, from_attributes=True) for e in recent],
        rules=rules_dict(),
    )
