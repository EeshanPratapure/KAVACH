"""TRUSTLINE inbound commands (Phase 11): read-only answers, checked against the sender's own role.

Commands: STATUS, MY TASKS, PENDING APPROVALS, CENTRE STATUS [code], HELP. Each answer uses the same
permissions as the portal (RBAC and centre isolation). Nothing here changes any record: a message that
looks like a decision (APPROVE, REJECT, YES …) gets a pointer to the portal and is logged as refused.
"""

import re
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config import settings
from models import (ApprovalRound, AuditLog, AuthorizationCapsule, Centre, CentrePackage, Exam, Investigation,
                    Notification, Paper, Question, TrusteeDecision, User)
from services.trustline import now

DECISION_WORDS = ("APPROVE", "APPROVED", "REJECT", "REJECTED", "YES", "NO", "OK", "OKAY", "ACCEPT", "CONFIRM",
                  "RELEASE", "SIGN", "AGREE", "DENY", "DECLINE")
MAX_REPLY = 1200


def parse(text: str) -> tuple[str, str]:
    """(command, argument). Unknown text → ("UNKNOWN", "")."""
    words = re.sub(r"[^A-Z0-9\- ]", " ", (text or "").upper()).split()
    if not words:
        return "HELP", ""
    joined = " ".join(words)
    if words[0] in DECISION_WORDS:
        return "DECISION", ""
    if joined in ("HELP", "HI", "HELLO", "MENU", "START", "COMMANDS"):
        return "HELP", ""
    if joined == "STATUS":
        return "STATUS", ""
    if joined in ("MY TASKS", "TASKS", "MY TASK", "TODO"):
        return "MY TASKS", ""
    if joined in ("PENDING APPROVALS", "PENDING APPROVAL", "APPROVALS"):
        return "PENDING APPROVALS", ""
    if words[:2] in (["CENTRE", "STATUS"], ["CENTER", "STATUS"]):
        return "CENTRE STATUS", words[2] if len(words) > 2 else ""
    return "UNKNOWN", ""


def available(user: User) -> list[str]:
    cmds = ["STATUS", "MY TASKS"]
    if user.can("approvals.read") or user.can("papers.approve"):
        cmds.append("PENDING APPROVALS")
    if user.can("centre.view_own") or user.can("distribution.read"):
        cmds.append("CENTRE STATUS")
    return cmds + ["HELP"]


def _link(path: str = "") -> str:
    return f"{settings.app_url}{path}"


def _latest_exam(db: Session) -> Exam | None:
    return db.scalar(select(Exam).order_by(Exam.id.desc()).limit(1))


def _round_line(db: Session, rnd: ApprovalRound) -> str:
    approvals = db.scalar(select(func.count()).select_from(TrusteeDecision).where(
        TrusteeDecision.round_id == rnd.id, TrusteeDecision.decision == "approve")) or 0
    return f"{rnd.code}: paper {rnd.paper.code}, {approvals}/{rnd.required} approvals, package {rnd.package_sha256[:12]}…"


def _live_package(db: Session, centre_id: int) -> CentrePackage | None:
    return db.scalar(select(CentrePackage).where(CentrePackage.centre_id == centre_id,
                                                 CentrePackage.status != "superseded")
                     .order_by(CentrePackage.id.desc()).limit(1))


PACKAGE_WORDS = {"published": "ready to download and verify", "verified": "verified — centre READY",
                 "failed": "verification FAILED — do not use it", "awaiting_transfer": "sealed, awaiting AIRLOCK/offline transfer",
                 "transferred": "transferred to the offline centre"}


def _centre_line(db: Session, centre: Centre) -> str:
    pkg = _live_package(db, centre.id)
    line = f"{centre.code} {centre.name} ({centre.mode}): "
    if pkg is None:
        return line + "no package yet."
    line += f"package {pkg.code} {PACKAGE_WORDS.get(pkg.status, pkg.status)}."
    if centre.mode == "offline":
        cap = db.scalar(select(AuthorizationCapsule).where(AuthorizationCapsule.package_id == pkg.id)
                        .order_by(AuthorizationCapsule.id.desc()).limit(1))
        if cap is not None:
            released = getattr(cap, "released_at", None)
            line += f" AIRLOCK authorization {cap.status}" + (", released under dual custody." if released else ".")
    return line


def _status(db: Session, user: User) -> str:
    head = f"{user.role.name} {user.username}."
    if user.can("dashboard.view"):
        exam = _latest_exam(db)
        if exam is None:
            return f"{head} No examination has been created yet."
        paper = exam.paper
        lines = [f"{head} Latest exam {exam.code} — {exam.name}."]
        if paper is None:
            lines.append("No paper generated yet.")
        else:
            lines.append(f"Paper {paper.code}: {paper.status}.")
            rnd = db.scalar(select(ApprovalRound).where(ApprovalRound.paper_id == paper.id)
                            .order_by(ApprovalRound.id.desc()).limit(1))
            if rnd is not None:
                lines.append(f"Approval round {_round_line(db, rnd)} ({rnd.status}).")
        counts = dict(db.execute(select(CentrePackage.status, func.count()).where(
            CentrePackage.exam_id == exam.id, CentrePackage.status != "superseded").group_by(CentrePackage.status)).all())
        if counts:
            lines.append("Packages: " + ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in sorted(counts.items())) + ".")
        return " ".join(lines)
    if user.can("papers.approve"):
        waiting = _awaiting_trustee(db, user)
        return f"{head} {len(waiting)} paper(s) await your decision." if waiting else f"{head} Nothing awaits your decision."
    if user.setter_id is not None:
        counts = dict(db.execute(select(Question.status, func.count()).where(Question.setter_id == user.setter_id)
                                 .group_by(Question.status)).all())
        parts = ", ".join(f"{counts.get(s, 0)} {s}" for s in ("draft", "pending", "approved", "rejected"))
        return f"{head} Your questions: {parts}."
    if user.centre is not None:
        return f"{head} {_centre_line(db, user.centre)}"
    return head


def _awaiting_trustee(db: Session, user: User) -> list[ApprovalRound]:
    if user.trustee_id is None:
        return []
    decided = set(db.scalars(select(TrusteeDecision.round_id).where(TrusteeDecision.trustee_id == user.trustee_id)))
    return [r for r in db.scalars(select(ApprovalRound).where(ApprovalRound.status == "open").order_by(ApprovalRound.id))
            if r.id not in decided]


def _tasks(db: Session, user: User) -> str:
    tasks: list[str] = []
    if user.setter_id is not None:
        rejected = list(db.scalars(select(Question.code).where(Question.setter_id == user.setter_id,
                                                               Question.status == "rejected").limit(5)))
        drafts = db.scalar(select(func.count()).select_from(Question).where(
            Question.setter_id == user.setter_id, Question.status == "draft")) or 0
        if rejected:
            tasks.append(f"Correct rejected question(s): {', '.join(rejected)}.")
        if drafts:
            tasks.append(f"{drafts} draft(s) not yet submitted.")
    if user.can("questions.review"):
        pending = db.scalar(select(func.count()).select_from(Question).where(Question.status == "pending")) or 0
        if pending:
            tasks.append(f"{pending} question(s) awaiting review.")
    if user.can("papers.generate"):
        drafts = list(db.scalars(select(Paper.code).where(Paper.status == "draft").limit(5)))
        if drafts:
            tasks.append(f"Finalise draft paper(s): {', '.join(drafts)}.")
        failed = db.scalar(select(func.count()).select_from(CentrePackage).where(CentrePackage.status == "failed")) or 0
        if failed:
            tasks.append(f"{failed} centre package(s) failed verification — reissue them.")
    if user.can("papers.approve"):
        for rnd in _awaiting_trustee(db, user)[:5]:
            tasks.append(f"Review {_round_line(db, rnd)}. Decide only in the portal: {_link('/trustee')}")
    if user.can("centre.packages") and user.centre is not None:
        pkg = _live_package(db, user.centre.id)
        if pkg is not None and pkg.status == "published":
            tasks.append(f"Download and verify package {pkg.code} in the Centre Desk.")
        elif pkg is not None and pkg.status == "failed":
            tasks.append(f"Package {pkg.code} failed verification — contact the Exam Controller.")
        elif pkg is not None and pkg.status == "awaiting_transfer":
            tasks.append("Provision the AIRLOCK vault while online (open /airlock).")
    if user.can("forensics.investigate"):
        open_cases = db.scalar(select(func.count()).select_from(Investigation).where(Investigation.status == "open")) or 0
        if open_cases:
            tasks.append(f"{open_cases} open investigation(s).")
    if user.can("audit.read"):
        since = now() - timedelta(hours=24)
        critical = db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.severity == "critical", AuditLog.timestamp >= since)) or 0
        if critical:
            tasks.append(f"{critical} critical audit event(s) in the last 24 h.")
    if user.role.code == "SUPER_ADMIN":
        failed = db.scalar(select(func.count()).select_from(Notification).where(Notification.status == "failed")) or 0
        if failed:
            tasks.append(f"{failed} WhatsApp message(s) failed.")
    if not tasks:
        return "No open tasks for you right now."
    return "Your tasks:\n- " + "\n- ".join(tasks)


def _pending_approvals(db: Session, user: User) -> tuple[str, str]:
    if not (user.can("approvals.read") or user.can("papers.approve")):
        return "PENDING APPROVALS is not available for your role.", "refused"
    rounds = list(db.scalars(select(ApprovalRound).where(ApprovalRound.status == "open").order_by(ApprovalRound.id)))
    if not rounds:
        return "No approval round is open.", "answered"
    mine = {r.id for r in _awaiting_trustee(db, user)} if user.trustee_id else set()
    lines = []
    for r in rounds[:5]:
        suffix = (" — awaiting your decision" if r.id in mine else " — you have decided") if user.trustee_id else ""
        lines.append(_round_line(db, r) + suffix)
    return "Open approval rounds:\n- " + "\n- ".join(lines) + f"\nDecide only in the portal: {_link('/trustee' if user.trustee_id else '/approvals')}", "answered"


def _centre_status(db: Session, user: User, code: str) -> tuple[str, str]:
    if user.can("distribution.read"):
        if code:
            centre = db.scalar(select(Centre).where(Centre.code == code))
            return (_centre_line(db, centre), "answered") if centre else (f"No centre {code}.", "answered")
        exam = _latest_exam(db)
        counts = dict(db.execute(select(CentrePackage.status, func.count()).where(
            CentrePackage.exam_id == (exam.id if exam else -1), CentrePackage.status != "superseded")
            .group_by(CentrePackage.status)).all())
        if not counts:
            return "No centre packages have been built for the latest exam.", "answered"
        return (f"Centres for {exam.code}: " + ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in sorted(counts.items()))
                + ". Send CENTRE STATUS <code> for one centre.", "answered")
    if user.can("centre.view_own") and user.centre is not None:
        if code and code != user.centre.code:
            return "You can only ask about your own centre.", "refused_centre"
        return _centre_line(db, user.centre), "answered"
    return "CENTRE STATUS is not available for your role.", "refused"


def answer(db: Session, user: User, text: str) -> tuple[str, str, str]:
    """(command, reply, outcome). Outcomes: answered | refused | refused_centre | decision_refused | help."""
    command, arg = parse(text)
    if command == "DECISION":
        return command, ("TRUSTLINE cannot approve, reject or release anything. Decisions are made only in the "
                         f"KAVACH portal after signing in: {_link('/trustee' if user.trustee_id else '')}"), "decision_refused"
    if command in ("HELP", "UNKNOWN"):
        intro = "" if command == "HELP" else "Command not recognised. "
        return command, f"{intro}KAVACH TRUSTLINE commands for {user.role.name}: {', '.join(available(user))}. Replies are read-only.", "help"
    if command == "STATUS":
        reply, outcome = _status(db, user), "answered"
    elif command == "MY TASKS":
        reply, outcome = _tasks(db, user), "answered"
    elif command == "PENDING APPROVALS":
        reply, outcome = _pending_approvals(db, user)
    else:
        reply, outcome = _centre_status(db, user, arg)
    return command, reply[:MAX_REPLY], outcome
