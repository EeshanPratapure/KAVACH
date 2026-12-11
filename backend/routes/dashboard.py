"""Command Centre summary: one read-only endpoint aggregating live database figures.
Drafts are not counted: a question counts once it has been submitted for review."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from database import get_db
from models import AuditLog, Centre, Exam, Paper, Question, Setter, Topic, Trustee, User, VaultDevice
from schemas.dashboard import (
    ActivityItem,
    CentreSummary,
    DashboardLive,
    DashboardSummary,
    LatestExam,
    QuestionSummary,
    RegionCentres,
    SetterProgress,
    TopicProgress,
    TrusteeIdentity,
)
from services.audit import verify_chain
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
            sample_approved=db.scalar(select(func.count(Question.id)).where(
                Question.status == "approved", Question.source == "seed")) or 0,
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


# Categories shown in the Command Centre activity feed. Sign-ins ("security") are summarised as counts, and
# leak investigations ("forensics") stay with the Audit Officer: the feed never names a case.
FEED_CATEGORIES = ("system", "question", "paper", "approval", "distribution", "offline", "airlock")


@router.get("/live", response_model=DashboardLive)
def dashboard_live(db: Session = Depends(get_db), _user: User = Depends(require("dashboard.view"))) -> DashboardLive:
    """Real-time figures for the Command Centre: the newest exam, recent audit events and security counters."""
    exam = db.scalars(select(Exam).order_by(Exam.created_at.desc(), Exam.id.desc()).limit(1)).first()
    latest = None
    if exam:
        paper = exam.paper
        latest = LatestExam(code=exam.code, name=exam.name, exam_date=exam.exam_date,
                            paper_code=paper.code if paper else None, paper_status=paper.status if paper else None,
                            paper_sha256=paper.sha256 if paper else None)
    events = db.scalars(select(AuditLog).where(AuditLog.category.in_(FEED_CATEGORIES))
                        .order_by(AuditLog.id.desc()).limit(8)).all()
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    chain = verify_chain(db)
    return DashboardLive(
        latest_exam=latest,
        activity=[ActivityItem(id=e.id, timestamp=e.timestamp, category=e.category, action=e.action, actor=e.actor,
                               target=e.target, severity=e.severity, entry_hash=e.entry_hash) for e in events],
        failed_logins_24h=db.scalar(select(func.count(AuditLog.id)).where(
            AuditLog.action == "Sign-in failed", AuditLog.timestamp >= since)) or 0,
        security_warnings_24h=db.scalar(select(func.count(AuditLog.id)).where(
            AuditLog.category == "security", AuditLog.severity != "info", AuditLog.timestamp >= since)) or 0,
        chain_intact=chain["intact"], chain_checked=chain["checked"],
        offline_centres=db.scalar(select(func.count(Centre.id)).where(Centre.mode == "offline")) or 0,
        vaults_registered=db.scalar(select(func.count(func.distinct(VaultDevice.centre_id)))
                                    .where(VaultDevice.revoked_at.is_(None))) or 0,
    )
