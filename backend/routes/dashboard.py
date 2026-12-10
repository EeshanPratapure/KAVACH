"""Command Centre summary: one read-only endpoint aggregating live database figures.
Drafts are not counted: a question counts once it has been submitted for review."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from database import get_db
from models import Centre, Paper, Question, Setter, Topic, Trustee, User
from schemas.dashboard import (
    CentreSummary,
    DashboardSummary,
    QuestionSummary,
    RegionCentres,
    SetterProgress,
    TopicProgress,
    TrusteeIdentity,
)
from services.auth import require
from utils import constants as C

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

REGION_ORDER = ["North", "West", "South", "East", "Central", "North-East"]


def _count_if(condition):
    return func.sum(case((condition, 1), else_=0))


@router.get("/summary", response_model=DashboardSummary)
def dashboard_summary(db: Session = Depends(get_db), _user: User = Depends(require("dashboard.view"))) -> DashboardSummary:
    # --- centres, grouped by region ---
    region_rows = db.execute(
        select(Centre.region, _count_if(Centre.mode == "online"), _count_if(Centre.mode == "offline"))
        .group_by(Centre.region)
    ).all()
    regions = sorted(
        (RegionCentres(region=r, online=on or 0, offline=off or 0) for r, on, off in region_rows),
        key=lambda x: REGION_ORDER.index(x.region) if x.region in REGION_ORDER else 99,
    )
    online = sum(r.online for r in regions)
    offline = sum(r.offline for r in regions)

    # --- questions per topic: status and difficulty breakdown ---
    topic_rows = db.execute(
        select(
            Topic.code,
            Topic.name,
            func.count(Question.id),
            _count_if(Question.status == "approved"),
            _count_if(Question.status == "pending"),
            _count_if(Question.status == "rejected"),
            _count_if(Question.difficulty == "easy"),
            _count_if(Question.difficulty == "medium"),
            _count_if(Question.difficulty == "hard"),
        )
        .join(Question, (Question.topic_id == Topic.id) & (Question.status != "draft"), isouter=True)
        .group_by(Topic.id)
        .order_by(Topic.id)
    ).all()
    per_topic_target = C.TOTAL_QUESTIONS // C.TOTAL_TOPICS
    topics = [
        TopicProgress(
            code=code, name=name, target=per_topic_target, total=total or 0,
            approved=a or 0, pending=p or 0, rejected=r or 0, easy=e or 0, medium=m or 0, hard=h or 0,
        )
        for code, name, total, a, p, r, e, m, h in topic_rows
    ]

    # --- setter contributions ---
    setter_rows = db.execute(
        select(
            Setter.code,
            Setter.name,
            Setter.institution,
            Setter.quota,
            func.count(Question.id),
            _count_if(Question.status == "approved"),
            _count_if(Question.status == "pending"),
            _count_if(Question.status == "rejected"),
        )
        .join(Question, (Question.setter_id == Setter.id) & (Question.status != "draft"), isouter=True)
        .group_by(Setter.id)
        .order_by(Setter.id)
    ).all()
    setters = [
        SetterProgress(code=c, name=n, institution=i, quota=q, submitted=s or 0, approved=a or 0,
                       pending=p or 0, rejected=r or 0)
        for c, n, i, q, s, a, p, r in setter_rows
    ]

    trustees = [
        TrusteeIdentity(code=t.code, name=t.name, designation=t.designation)
        for t in db.scalars(select(Trustee).order_by(Trustee.id))
    ]

    return DashboardSummary(
        generated_at=datetime.now(timezone.utc),
        centres=CentreSummary(total=online + offline, online=online, offline=offline, by_region=regions),
        questions=QuestionSummary(
            target=C.TOTAL_QUESTIONS,
            total=sum(t.total for t in topics),
            approved=sum(t.approved for t in topics),
            pending=sum(t.pending for t in topics),
            rejected=sum(t.rejected for t in topics),
            by_difficulty={
                "easy": sum(t.easy for t in topics),
                "medium": sum(t.medium for t in topics),
                "hard": sum(t.hard for t in topics),
            },
            by_topic=topics,
        ),
        setters=setters,
        trustees=trustees,
        papers=db.scalar(select(func.count(Paper.id))) or 0,
        rules=C.rules_dict(),
    )
