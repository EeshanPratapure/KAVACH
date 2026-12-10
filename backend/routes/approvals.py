"""Trustee approval API (Phase 6). Business rules live in services/approvals.py.

Access
- Exam Controller (`papers.generate`): submit a finalised paper, withdraw an open round, see
  progress and every decision (read-only).
- Trustee (`papers.approve` + linked trustee): list rounds, open a paper for review (one-time
  token), approve or reject with a comment. Other trustees' decisions stay hidden until the round
  closes, so each trustee decides independently.
- Super Admin and Audit Officer (`approvals.read`): read-only view of rounds and verification.
Everything that changes data runs in one transaction and is written to the audit log.
"""

from collections import Counter

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from database import get_db, transaction
from models import ApprovalRound, Exam, Paper, PaperVariant, Topic, Trustee, TrusteeDecision, User
from schemas.approvals import (
    ApprovalStatus,
    DecisionIn,
    DecisionOut,
    DecisionResult,
    ManifestVariant,
    PublicKeyOut,
    ReviewPackage,
    RoundOut,
    TrusteeBrief,
    VerifyReport,
    WithdrawIn,
)
from schemas.papers import CentreBrief
from services import approvals as engine
from services import notify, signing
from services.audit import log_event
from services.auth import actor_label, require
from utils import constants as C

router = APIRouter(prefix="/api/approvals", tags=["approvals"])
can_generate = require("papers.generate")
can_approve = require("papers.approve")
can_view = require("papers.generate", "papers.approve", "approvals.read", any_of=True)
can_oversee = require("papers.generate", "approvals.read", any_of=True)


# ---------- loading ----------

def _paper_options():
    return (selectinload(Paper.items), selectinload(Paper.variants).selectinload(PaperVariant.centre),
            selectinload(Paper.rounds).selectinload(ApprovalRound.decisions).selectinload(TrusteeDecision.trustee))


def _exam(db: Session, exam_id: int) -> Exam:
    exam = db.scalar(select(Exam).where(Exam.id == exam_id).options(
        selectinload(Exam.centres), *[selectinload(Exam.paper).options(o) for o in _paper_options()])
        .execution_options(populate_existing=True))  # always fresh: sessions don't expire on commit
    if exam is None:
        raise HTTPException(404, f"Exam {exam_id} not found.")
    if exam.paper is None or not exam.paper.items:
        raise HTTPException(404, "No paper has been generated for this exam yet.")
    return exam


def _round(db: Session, round_id: int) -> tuple[ApprovalRound, Paper, Exam]:
    rnd = db.get(ApprovalRound, round_id)
    if rnd is None:
        raise HTTPException(404, f"Approval round {round_id} not found.")
    paper = db.get(Paper, rnd.paper_id)
    exam = _exam(db, paper.exam_id)
    rnd = next(r for r in exam.paper.rounds if r.id == round_id)
    return rnd, exam.paper, exam


def _brief(t: Trustee) -> TrusteeBrief:
    return TrusteeBrief(code=t.code, name=t.name, designation=t.designation)


def _is_trustee_view(user: User) -> bool:
    return user.role.code == "TRUSTEE"


def _round_out(db: Session, rnd: ApprovalRound, paper: Paper, exam: Exam, viewer: User) -> RoundOut:
    modes = Counter(v["mode"] for v in rnd.manifest.get("variants", []))
    mine = next((d for d in rnd.decisions if viewer.trustee_id and d.trustee_id == viewer.trustee_id), None)
    hidden = _is_trustee_view(viewer) and rnd.status == "open"
    decisions = None
    approvals = rejections = None
    if not hidden:
        report = engine.verify_round(db, rnd, paper, exam)
        checks = {c["decision_id"]: c for c in report["decisions"]}
        decisions = [DecisionOut(trustee=_brief(d.trustee), decision=d.decision, comment=d.comment,
                                 decided_at=d.decided_at, package_sha256=d.package_sha256, key_id=d.key_id,
                                 signature=d.signature, signature_valid=checks[d.id]["valid"],
                                 problems=checks[d.id]["problems"]) for d in rnd.decisions]
        approvals = sum(1 for d in rnd.decisions if d.decision == "approve")
        rejections = sum(1 for d in rnd.decisions if d.decision == "reject")
    can_decide = (rnd.status == "open" and _is_trustee_view(viewer) and viewer.trustee is not None
                  and mine is None and rnd.submitted_by_user_id != viewer.id)
    return RoundOut(
        id=rnd.id, code=rnd.code, round_no=rnd.round_no, status=rnd.status, required=rnd.required,
        total_trustees=C.TOTAL_TRUSTEES, exam_id=exam.id, exam_code=exam.code, exam_name=exam.name,
        exam_date=exam.exam_date, paper_code=paper.code, paper_status=paper.status,
        paper_sha256=rnd.paper_sha256, package_sha256=rnd.package_sha256,
        centres=sum(modes.values()), online=modes["online"], offline=modes["offline"],
        submitted_by=rnd.submitted_by, submitted_at=rnd.submitted_at, closed_at=rnd.closed_at,
        closed_reason=rnd.closed_reason, approvals=approvals, rejections=rejections, decisions=decisions,
        my_decision=mine.decision if mine else None, can_decide=can_decide,
    )


def _void_if_changed(db: Session, rnd: ApprovalRound, paper: Paper, exam: Exam, actor: str,
                     tasks: BackgroundTasks) -> None:
    """If the paper no longer matches the round's package hash, void the round (committed on its
    own, so the record survives) and stop the request."""
    if rnd.status != "open":
        return
    state = engine.integrity(paper, exam, rnd)
    if state["package_ok"] and state["paper_ok"]:
        return
    with transaction(db):
        engine.invalidate(rnd, paper, "The paper changed after it was submitted; every decision in this round is void.")
        log_event(db, category="security", action="Approval round voided: paper changed", actor=actor,
                  target=rnd.code, severity="critical",
                  details={"expected": rnd.package_sha256, "found": state["current_package_sha256"]}, commit=False)
        ids = notify.queue(db, event="round_invalidated", users=notify.controller_users(db, rnd)
                           + notify.trustee_users(db), title=f"Approval voided: {paper.code}",
                           body=f"Paper {paper.code} changed after submission. Round {rnd.code} is void and "
                                "needs a new submission.", href=f"/papers/{exam.id}", rnd=rnd)
    tasks.add_task(notify.deliver, ids)
    raise HTTPException(409, "The paper changed after it was submitted, so this approval round has been voided. "
                             "The Exam Controller must submit it again.")


# ---------- Exam Controller ----------

@router.get("/exams/{exam_id}", response_model=ApprovalStatus)
def exam_status(exam_id: int, db: Session = Depends(get_db), user: User = Depends(can_oversee)) -> ApprovalStatus:
    exam = _exam(db, exam_id)
    paper = exam.paper
    rounds = [_round_out(db, r, paper, exam, user) for r in sorted(paper.rounds, key=lambda r: -r.round_no)]
    current = rounds[0] if rounds and rounds[0].status == "open" else None
    return ApprovalStatus(paper_status=paper.status, current=current, rounds=rounds,
                          can_submit=paper.status in ("finalised", "rejected"),
                          eligible_for_distribution=engine.release_eligible(db, paper, exam))


@router.post("/exams/{exam_id}/submit", response_model=ApprovalStatus)
def submit(exam_id: int, tasks: BackgroundTasks, db: Session = Depends(get_db),
           user: User = Depends(can_generate)) -> ApprovalStatus:
    exam = _exam(db, exam_id)
    with transaction(db):
        rnd = engine.open_round(db, exam.paper, exam, user)
        log_event(db, category="approval", action="Paper submitted for trustee approval", actor=actor_label(user),
                  target=rnd.code, details={"paper": exam.paper.code, "package_sha256": rnd.package_sha256,
                                            "required": rnd.required}, commit=False)
        ids = notify.queue(db, event="round_opened", users=notify.trustee_users(db),
                           title=f"Approval needed: {exam.paper.code}",
                           body=f"Paper {exam.paper.code} for {exam.name} awaits your trustee review "
                                f"(round {rnd.code}, package {rnd.package_sha256[:12]}…).",
                           href=f"/trustee/rounds/{rnd.id}", rnd=rnd)
    tasks.add_task(notify.deliver, ids)
    return exam_status(exam_id, db, user)


@router.post("/exams/{exam_id}/withdraw", response_model=ApprovalStatus)
def withdraw(exam_id: int, data: WithdrawIn, tasks: BackgroundTasks, db: Session = Depends(get_db),
             user: User = Depends(can_generate)) -> ApprovalStatus:
    exam = _exam(db, exam_id)
    rnd = engine.latest_round(exam.paper)
    if rnd is None:
        raise HTTPException(409, "This paper has no approval round.")
    with transaction(db):
        engine.withdraw(rnd, exam.paper, data.reason.strip() or "Withdrawn by the Exam Controller.")
        log_event(db, category="approval", action="Approval round withdrawn", actor=actor_label(user),
                  target=rnd.code, severity="warning", details={"reason": data.reason.strip()}, commit=False)
        ids = notify.queue(db, event="round_closed", users=notify.trustee_users(db),
                           title=f"Withdrawn: {exam.paper.code}",
                           body=f"Round {rnd.code} for paper {exam.paper.code} was withdrawn. No action needed.",
                           href="/trustee", rnd=rnd)
    tasks.add_task(notify.deliver, ids)
    return exam_status(exam_id, db, user)


# ---------- everyone with access ----------

@router.get("/rounds", response_model=list[RoundOut])
def list_rounds(db: Session = Depends(get_db), user: User = Depends(can_view)) -> list[RoundOut]:
    out: list[RoundOut] = []
    for rnd in db.scalars(select(ApprovalRound).order_by(ApprovalRound.submitted_at.desc(), ApprovalRound.id.desc())):
        r, paper, exam = _round(db, rnd.id)
        out.append(_round_out(db, r, paper, exam, user))
    return out


@router.get("/rounds/{round_id}", response_model=RoundOut)
def get_round(round_id: int, db: Session = Depends(get_db), user: User = Depends(can_view)) -> RoundOut:
    rnd, paper, exam = _round(db, round_id)
    return _round_out(db, rnd, paper, exam, user)


@router.get("/rounds/{round_id}/verify", response_model=VerifyReport)
def verify(round_id: int, db: Session = Depends(get_db), user: User = Depends(can_view)) -> VerifyReport:
    rnd, paper, exam = _round(db, round_id)
    if _is_trustee_view(user) and rnd.status == "open":
        raise HTTPException(403, "Decisions stay hidden from trustees until the round closes.")
    report = engine.verify_round(db, rnd, paper, exam)
    log_event(db, category="approval", action="Approval signatures verified", actor=actor_label(user),
              target=rnd.code, severity="info" if report["all_signatures_valid"] and report["package_ok"] else "warning",
              details={"valid_approvals": report["valid_approvals"], "package_ok": report["package_ok"],
                       "all_signatures_valid": report["all_signatures_valid"]})
    return VerifyReport(**report)


@router.get("/public-keys", response_model=list[PublicKeyOut])
def public_keys(db: Session = Depends(get_db), _user: User = Depends(can_view)) -> list[PublicKeyOut]:
    return [PublicKeyOut(trustee=_brief(t), algorithm=signing.ALGORITHM, public_key=t.public_key,
                         key_id=signing.key_id(t.public_key) if t.public_key else None)
            for t in db.scalars(select(Trustee).order_by(Trustee.code))]


# ---------- Trustee ----------

@router.post("/rounds/{round_id}/review", response_model=ReviewPackage)
def review(round_id: int, tasks: BackgroundTasks, db: Session = Depends(get_db),
           user: User = Depends(can_approve)) -> ReviewPackage:
    """Open the paper for review. Returns the content and a one-time token for the decision."""
    rnd, paper, exam = _round(db, round_id)
    _void_if_changed(db, rnd, paper, exam, actor_label(user), tasks)
    engine.check_can_decide(db, rnd, user)
    with transaction(db):
        token, expires = engine.issue_challenge(db, rnd, user)
        log_event(db, category="approval", action="Paper opened for trustee review", actor=actor_label(user),
                  target=rnd.code, details={"paper": paper.code}, commit=False)
    topics = {t.id: t.name for t in db.scalars(select(Topic))}
    items = [{
        "position": it.position, "question_id": it.question_id, "code": it.snapshot["code"],
        "text": it.snapshot["text"], "options": it.snapshot["options"],
        "correct_index": it.snapshot["correct_index"], "explanation": it.snapshot["explanation"],
        "difficulty": it.difficulty, "topic": it.snapshot["topic"], "setter": it.snapshot["setter"],
    } for it in sorted(paper.items, key=lambda it: it.position)]
    variants = [ManifestVariant(code=v.code, centre=CentreBrief(
        id=v.centre.id, code=v.centre.code, name=v.centre.name, city=v.centre.city, state=v.centre.state,
        region=v.centre.region, mode=v.centre.mode)) for v in paper.variants]
    return ReviewPackage(round=_round_out(db, rnd, paper, exam, user), instructions=exam.instructions,
                         duration_minutes=exam.duration_minutes,
                         topic_names=[topics[t] for t in exam.topic_order if t in topics],
                         items=items, variants=variants, review_token=token, token_expires_at=expires)


@router.post("/rounds/{round_id}/decision", response_model=DecisionResult)
def decide(round_id: int, data: DecisionIn, tasks: BackgroundTasks, db: Session = Depends(get_db),
           user: User = Depends(can_approve)) -> DecisionResult:
    rnd, paper, exam = _round(db, round_id)
    _void_if_changed(db, rnd, paper, exam, actor_label(user), tasks)
    with transaction(db):
        row = engine.record_decision(db, rnd, paper, exam, user, decision=data.decision, comment=data.comment,
                                     package_sha256=data.package_sha256, token=data.review_token)
        trustee = user.trustee
        log_event(db, category="approval", action="Paper approved by trustee" if row.decision == "approve"
                  else "Paper rejected by trustee", actor=actor_label(user), target=rnd.code,
                  severity="info" if row.decision == "approve" else "warning",
                  details={"trustee": trustee.code, "package_sha256": rnd.package_sha256, "key_id": row.key_id,
                           "signature": row.signature[:32] + "…", "comment": row.comment[:200]}, commit=False)
        controllers = notify.controller_users(db, rnd)
        ids = notify.queue(db, event="decision", users=controllers,
                           title=f"{trustee.code} {'approved' if row.decision == 'approve' else 'rejected'} {paper.code}",
                           body=f"Trustee {trustee.code} {'approved' if row.decision == 'approve' else 'rejected'} "
                                f"paper {paper.code} (round {rnd.code})."
                                + (f" Reason: {row.comment}" if row.decision == "reject" else ""),
                           href=f"/papers/{exam.id}", rnd=rnd)
        outcome, message = "recorded", "Your signed decision was recorded."
        if rnd.status == "approved":
            outcome = "approved"
            message = f"Your approval completed the {rnd.required} verified approvals needed: the paper is now approved."
            log_event(db, category="approval", action="Paper approved for release", actor="system",
                      target=paper.code, details={"round": rnd.code, "package_sha256": rnd.package_sha256},
                      commit=False)
            ids += notify.queue(db, event="round_closed", users=notify.trustee_users(db) + controllers,
                                title=f"Approved: {paper.code}",
                                body=f"Paper {paper.code} reached {rnd.required} verified trustee approvals and is "
                                     "approved for centre distribution.", href="/approvals", rnd=rnd)
        elif rnd.status == "rejected":
            outcome, message = "rejected", "Your rejection was recorded. The paper's release is stopped."
            ids += notify.queue(db, event="round_closed", users=[u for u in notify.trustee_users(db) if u.id != user.id],
                                title=f"Rejected: {paper.code}",
                                body=f"Paper {paper.code} was rejected by a trustee; round {rnd.code} is closed. "
                                     "No further action needed.", href="/trustee", rnd=rnd)
    tasks.add_task(notify.deliver, ids)
    rnd, paper, exam = _round(db, round_id)
    return DecisionResult(round=_round_out(db, rnd, paper, exam, user), outcome=outcome, message=message)
