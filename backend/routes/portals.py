"""Role dashboards (Phase 4). Each endpoint returns only what that role is allowed to see."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from database import get_db
from models import (ApprovalRound, AuditLog, Centre, Permission, Question, Role, Topic, Trustee, TrusteeDecision,
                    User, UserSession)
from schemas.auth import (
    AccessOverview,
    AdminUserOut,
    AuditEventOut,
    AuditOverview,
    CentreOverview,
    CountByKey,
    LinkedRecord,
    PermissionOut,
    Readiness,
    RejectedItem,
    RoleMatrixRow,
    SetterOverview,
    TopicReadiness,
    TrusteeOverview,
    TrusteeSummary,
)
from services.audit import verify_chain
from services.auth import require
from services.question_bank import eligible_for_paper
from utils import constants as C

router = APIRouter(prefix="/api", tags=["portals"])

PER_DIFFICULTY = C.QUESTIONS_PER_TOPIC_IN_PAPER // 3  # 3 easy + 3 medium + 3 hard per topic


def _count_if(cond):
    return func.sum(case((cond, 1), else_=0))


def _since(hours: int) -> datetime:
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).replace(tzinfo=None)


# ---------------- Question Setter ----------------

@router.get("/setter/overview", response_model=SetterOverview)
def setter_overview(db: Session = Depends(get_db), user: User = Depends(require("questions.read_own"))) -> SetterOverview:
    s = user.setter
    if s is None:
        raise HTTPException(403, "This account is not linked to a question setter.")
    mine = Question.setter_id == s.id
    total, draft, pending, approved, rejected, dups = (v or 0 for v in db.execute(select(
        func.count(Question.id), _count_if(Question.status == "draft"), _count_if(Question.status == "pending"),
        _count_if(Question.status == "approved"), _count_if(Question.status == "rejected"),
        _count_if(Question.duplicate_status == "suspected"),
    ).where(mine)).one())
    topic_counts = dict(db.execute(select(Question.topic_id, func.count()).where(mine).group_by(Question.topic_id)).all())
    by_topic = [CountByKey(key=t.code, label=t.name, count=topic_counts.get(t.id, 0))
                for t in db.scalars(select(Topic).order_by(Topic.id))]
    diff = dict(db.execute(select(Question.difficulty, func.count()).where(mine).group_by(Question.difficulty)).all())
    rejections = db.scalars(select(Question).where(mine, Question.status == "rejected")
                            .order_by(func.coalesce(Question.reviewed_at, Question.created_at).desc()).limit(8)).all()
    return SetterOverview(
        setter=LinkedRecord(id=s.id, code=s.code, name=s.name, detail=s.institution), quota=s.quota,
        total=total, draft=draft, pending=pending, approved=approved, rejected=rejected, duplicates=dups,
        by_topic=by_topic,
        by_difficulty=[CountByKey(key=d, label=d.title(), count=diff.get(d, 0)) for d in ("easy", "medium", "hard")],
        rejections=[RejectedItem(id=q.id, code=q.code, text=q.text, note=q.review_note or "", reviewed_at=q.reviewed_at)
                    for q in rejections],
    )


# ---------------- Exam Controller ----------------

@router.get("/controller/readiness", response_model=Readiness)
def bank_readiness(db: Session = Depends(get_db), _user: User = Depends(require("questions.read_all"))) -> Readiness:
    """Can the bank supply a valid paper? (90 questions, 9 per topic, 3 per difficulty, ≤6 per setter.)
    A quick feasibility check for the upcoming paper generator — not the generator itself."""
    rows = db.execute(eligible_for_paper(select(Question.topic_id, Question.difficulty, Question.setter_id))).all()
    per_setter: dict[int, int] = {}
    cells: dict[tuple[int, str], int] = {}
    topic_setters: dict[int, dict[int, int]] = {}
    for topic_id, difficulty, setter_id in rows:
        per_setter[setter_id] = per_setter.get(setter_id, 0) + 1
        cells[(topic_id, difficulty)] = cells.get((topic_id, difficulty), 0) + 1
        topic_setters.setdefault(topic_id, {}).setdefault(setter_id, 0)
        topic_setters[topic_id][setter_id] += 1
    capacity = sum(min(C.MAX_QUESTIONS_PER_SETTER_IN_PAPER, n) for n in per_setter.values())

    topics, issues = [], []
    for t in db.scalars(select(Topic).order_by(Topic.id)):
        e, m, h = (cells.get((t.id, d), 0) for d in ("easy", "medium", "hard"))
        t_issues = [f"needs {PER_DIFFICULTY - n} more approved {d}" for d, n in (("easy", e), ("medium", m), ("hard", h))
                    if n < PER_DIFFICULTY]
        setters_here = topic_setters.get(t.id, {})
        if sum(min(C.MAX_QUESTIONS_PER_SETTER_IN_PAPER, n) for n in setters_here.values()) < C.QUESTIONS_PER_TOPIC_IN_PAPER:
            t_issues.append("too few setters to respect the 6-per-setter cap")
        topics.append(TopicReadiness(id=t.id, code=t.code, name=t.name, easy=e, medium=m, hard=h, eligible=e + m + h,
                                     setters=len(setters_here), ready=not t_issues, issues=t_issues))
        issues += [f"{t.code}: {i}" for i in t_issues]
    if capacity < C.QUESTIONS_PER_PAPER:
        issues.append(f"Setter capacity {capacity} is below {C.QUESTIONS_PER_PAPER} with the 6-per-setter cap")
    pending = db.scalar(select(func.count(Question.id)).where(Question.status == "pending")) or 0
    dups = db.scalar(select(func.count(Question.id)).where(Question.duplicate_status == "suspected")) or 0
    return Readiness(ready=not issues, eligible=len(rows), pending_review=pending, duplicates=dups,
                     setter_capacity=capacity, paper_size=C.QUESTIONS_PER_PAPER, per_topic=C.QUESTIONS_PER_TOPIC_IN_PAPER,
                     per_difficulty=PER_DIFFICULTY, max_per_setter=C.MAX_QUESTIONS_PER_SETTER_IN_PAPER,
                     topics=topics, issues=issues)


# ---------------- Super Admin ----------------

def _failed_logins(db: Session, hours: int = 24) -> int:
    return db.scalar(select(func.count(AuditLog.id)).where(
        AuditLog.action == "Sign-in failed", AuditLog.timestamp >= _since(hours))) or 0


@router.get("/admin/access", response_model=AccessOverview)
def access_overview(db: Session = Depends(get_db), _user: User = Depends(require("users.manage"))) -> AccessOverview:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    live = dict(db.execute(select(UserSession.user_id, func.count()).where(
        UserSession.revoked_at.is_(None), UserSession.expires_at > now).group_by(UserSession.user_id)).all())
    users = []
    for u in db.scalars(select(User).order_by(User.role_id, User.username)):
        linked = (u.setter and f"{u.setter.code} · {u.setter.name}") or (u.trustee and f"{u.trustee.code} · {u.trustee.name}") \
            or (u.centre and f"{u.centre.code} · {u.centre.mode}") or "—"
        users.append(AdminUserOut(id=u.id, username=u.username, full_name=u.full_name, role=u.role.code,
                                  role_name=u.role.name, linked=linked, is_active=u.is_active,
                                  last_login_at=u.last_login_at, active_sessions=live.get(u.id, 0)))
    counts = dict(db.execute(select(User.role_id, func.count()).group_by(User.role_id)).all())
    roles = [RoleMatrixRow(code=r.code, name=r.name, description=r.description, users=counts.get(r.id, 0),
                           permissions=sorted(p.code for p in r.permissions))
             for r in db.scalars(select(Role).order_by(Role.id))]
    perms = [PermissionOut(code=p.code, description=p.description) for p in db.scalars(select(Permission).order_by(Permission.id))]
    return AccessOverview(users=users, roles=roles, permissions=perms, failed_logins_24h=_failed_logins(db))


# ---------------- Audit Officer ----------------

def _event(e: AuditLog) -> AuditEventOut:
    return AuditEventOut(id=e.id, timestamp=e.timestamp, category=e.category, action=e.action, actor=e.actor,
                         target=e.target, severity=e.severity, entry_hash=e.entry_hash)


@router.get("/audit/overview", response_model=AuditOverview)
def audit_overview(db: Session = Depends(get_db), _user: User = Depends(require("audit.read"))) -> AuditOverview:
    chain = verify_chain(db)
    since = _since(24)
    recent = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(25)).all()
    security = db.scalars(select(AuditLog).where(AuditLog.category == "security")
                          .order_by(AuditLog.id.desc()).limit(10)).all()
    return AuditOverview(
        chain_intact=chain["intact"], checked=chain["checked"], broken_at_id=chain["broken_at_id"],
        total=db.scalar(select(func.count(AuditLog.id))) or 0,
        by_category=dict(db.execute(select(AuditLog.category, func.count()).group_by(AuditLog.category)).all()),
        last_24h=db.scalar(select(func.count(AuditLog.id)).where(AuditLog.timestamp >= since)) or 0,
        warnings_24h=db.scalar(select(func.count(AuditLog.id)).where(
            AuditLog.timestamp >= since, AuditLog.severity != "info")) or 0,
        failed_logins_24h=_failed_logins(db),
        recent=[_event(e) for e in recent], security=[_event(e) for e in security],
    )


# ---------------- Trustee ----------------

@router.get("/trustee/overview", response_model=TrusteeOverview)
def trustee_overview(db: Session = Depends(get_db), user: User = Depends(require("papers.approve"))) -> TrusteeOverview:
    if user.trustee is None:
        raise HTTPException(403, "This account is not linked to a trustee.")
    accounts = {u.trustee_id: u for u in db.scalars(select(User).where(User.trustee_id.is_not(None)))}

    def summary(t: Trustee) -> TrusteeSummary:
        acc = accounts.get(t.id)
        return TrusteeSummary(code=t.code, name=t.name, designation=t.designation, has_account=acc is not None,
                              last_login_at=acc.last_login_at if acc else None)

    # Open rounds this trustee hasn't decided yet.
    decided = select(TrusteeDecision.round_id).where(TrusteeDecision.trustee_id == user.trustee_id)
    awaiting = db.scalar(select(func.count(ApprovalRound.id)).where(
        ApprovalRound.status == "open", ApprovalRound.id.not_in(decided))) or 0
    return TrusteeOverview(me=summary(user.trustee),
                           trustees=[summary(t) for t in db.scalars(select(Trustee).order_by(Trustee.id))],
                           required_approvals=C.MIN_TRUSTEE_APPROVALS, papers_awaiting=awaiting)


# ---------------- Centre Operator ----------------

@router.get("/centre/overview", response_model=CentreOverview)
def centre_overview(db: Session = Depends(get_db), user: User = Depends(require("centre.view_own"))) -> CentreOverview:
    c: Centre | None = user.centre
    if c is None:
        raise HTTPException(403, "This account is not linked to an examination centre.")
    operators = db.scalar(select(func.count(User.id)).where(User.centre_id == c.id)) or 0
    return CentreOverview(code=c.code, name=c.name, city=c.city, state=c.state, region=c.region, mode=c.mode,
                          capacity=c.capacity, status=c.status, device_bound=bool(c.device_fingerprint),
                          operators=operators)
