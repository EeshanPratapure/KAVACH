"""TRUSTLINE role-based notifications (Phase 11), driven by the audit log.

`services.audit.log_event` calls `on_audit_event` for every new entry, inside the same transaction, so
a notice exists exactly when the action it describes was saved. Each rule picks the people who need to
know (by role, own questions or own centre) and stores a short message with a portal link. Paper
approval notices (request, decision, quorum, voided round) are still sent by routes/approvals.py
(Phase 6), so they are not repeated here. Leak investigations never trigger a message.

Any error in a rule is logged and swallowed: a notification problem must never stop a KAVACH action.
"""

import logging
from datetime import timedelta
from typing import Callable

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from models import AuditLog, AuthorizationCapsule, Centre, CentrePackage, Exam, Question, Setter, User
from services.trustline import enqueue, now

logger = logging.getLogger("kavach.trustline")
SIGNIN_FAILURES = 5  # failed sign-ins for one username within 15 minutes = suspicious access


# ---------- recipients ----------

def by_role(db: Session, *roles: str) -> list[User]:
    return [u for u in db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.id)) if u.role.code in roles]


def centre_operators(db: Session, centre_ids: set[int]) -> list[User]:
    if not centre_ids:
        return []
    return [u for u in db.scalars(select(User).where(User.is_active.is_(True), User.centre_id.in_(centre_ids)))
            if u.role.code == "CENTRE_OPERATOR"]


def question_owners(db: Session, codes: list[str]) -> dict[int, tuple[User, list[str]]]:
    """setter user id -> (user, their question codes among `codes`)."""
    out: dict[int, tuple[User, list[str]]] = {}
    if not codes:
        return out
    rows = db.execute(select(Question.code, Question.setter_id).where(Question.code.in_(codes))).all()
    users = {u.setter_id: u for u in db.scalars(select(User).join(Setter, User.setter_id == Setter.id)
                                                .where(User.is_active.is_(True)))}
    for code, setter_id in rows:
        user = users.get(setter_id)
        if user is not None:
            out.setdefault(user.id, (user, []))[1].append(code)
    return out


def _codes(codes: list[str]) -> str:
    return ", ".join(codes[:6]) + (f" and {len(codes) - 6} more" if len(codes) > 6 else "")


def _centre_by_code(db: Session, code: str) -> Centre | None:
    return db.scalar(select(Centre).where(Centre.code == code)) if code else None


def incident(db: Session, e: AuditLog, *, text: str | None = None, key: str | None = None,
             title: str | None = None) -> None:
    """Security incident → Audit Officers and Super Admins (same incident at most once per 10 minutes)."""
    enqueue(db, event="incident", users=by_role(db, "AUDIT_OFFICER", "SUPER_ADMIN"), title=title or f"Security: {e.action}",
            body=text or f"Security incident: {e.action} ({e.target}). Review it in Audit Logs.",
            href="/audit", category="security", dedupe_key=key or f"incident:{e.action}:{e.target}", dedupe_minutes=10)


# ---------- rules ----------

def questions_submitted(db: Session, e: AuditLog) -> None:
    codes = e.details.get("codes") or []
    for user, mine in question_owners(db, codes).values():
        enqueue(db, event="question_submitted", users=[user], title="Questions submitted",
                body=f"Received for review: {_codes(mine)}. You will be told when they are reviewed.",
                href="/setter/questions", category="question")
    enqueue(db, event="review_pending", users=by_role(db, "EXAM_CONTROLLER"), title="Questions awaiting review",
            body=f"{len(codes)} question(s) submitted for review by {e.actor}.", href="/questions", category="question")


def questions_reviewed(db: Session, e: AuditLog) -> None:
    approved = e.action == "Questions approved"
    note = (e.details.get("note") or "").strip()
    for user, mine in question_owners(db, e.details.get("codes") or []).values():
        if approved:
            body = f"Approved: {_codes(mine)}."
        else:
            body = f"Needs correction: {_codes(mine)}." + (f" Reviewer note: {note[:160]}" if note else "")
        enqueue(db, event="question_approved" if approved else "question_rejected", users=[user],
                title="Questions approved" if approved else "Questions need correction", body=body,
                href="/setter/questions", category="question")


def paper_generated(db: Session, e: AuditLog) -> None:
    exam = db.scalar(select(Exam).where(Exam.code == e.details.get("exam", "")))
    verb = "regenerated" if e.action == "Paper regenerated" else "generated"
    enqueue(db, event="paper_generated", users=by_role(db, "EXAM_CONTROLLER"), title=f"Paper {verb}: {e.target}",
            body=f"Paper {e.target} {verb} for {e.details.get('exam', '')} with {e.details.get('questions', '?')} "
                 "questions. Check the validation and finalise it in the portal.",
            href=f"/papers/{exam.id}" if exam else "/papers", category="paper")


def paper_finalised(db: Session, e: AuditLog) -> None:
    exam = db.scalar(select(Exam).where(Exam.code == e.details.get("exam", "")))
    enqueue(db, event="paper_finalised", users=by_role(db, "EXAM_CONTROLLER"), title=f"Paper finalised: {e.target}",
            body=f"Paper {e.target} finalised (SHA-256 {str(e.details.get('sha256', ''))[:12]}…, "
                 f"{e.details.get('variants', 0)} centre variants). Submit it for trustee approval.",
            href=f"/papers/{exam.id}" if exam else "/papers", category="paper")


def packages_built(db: Session, e: AuditLog) -> None:
    exam = db.scalar(select(Exam).where(Exam.code == e.target))
    if exam is None:
        return
    enqueue(db, event="distribution", users=by_role(db, "EXAM_CONTROLLER"), title=f"Packages built: {exam.code}",
            body=f"{e.details.get('created', 0)} sealed package(s) built for {exam.code}: {e.details.get('online', 0)} "
                 f"online, {e.details.get('offline', 0)} offline.", href="/distribution", category="distribution")
    pkgs = list(db.scalars(select(CentrePackage).where(CentrePackage.exam_id == exam.id,
                                                       CentrePackage.status.in_(("published", "awaiting_transfer")))))
    ops: dict[int, list[User]] = {}
    for u in centre_operators(db, {p.centre_id for p in pkgs}):
        ops.setdefault(u.centre_id, []).append(u)
    for p in pkgs:
        if p.centre_id not in ops:
            continue
        online = p.status == "published"
        enqueue(db, event="package_ready", users=ops[p.centre_id], title=f"Package ready: {exam.code}",
                body=(f"Sealed package {p.code} for {exam.code} is ready. Sign in to download and verify it."
                      if online else f"Sealed package {p.code} for {exam.code} is ready for AIRLOCK pre-provisioning. "
                      "Open the AIRLOCK vault while online; keys are never sent by WhatsApp."),
                href="/centre" if online else "/airlock", category="distribution", dedupe_key=f"package_ready:{p.code}")


def package_reissued(db: Session, e: AuditLog) -> None:
    centre = _centre_by_code(db, e.details.get("centre", ""))
    if centre is not None:
        enqueue(db, event="package_ready", users=centre_operators(db, {centre.id}), title="Replacement package",
                body=f"A replacement package {e.target} was issued for your centre. Discard the old one and verify the new one.",
                href="/centre" if centre.mode == "online" else "/airlock", category="distribution",
                dedupe_key=f"package_ready:{e.target}")


def package_verified(db: Session, e: AuditLog) -> None:
    exam = db.scalar(select(Exam).where(Exam.code == e.details.get("exam", "")))
    if exam is None:
        return
    total, done = db.execute(select(func.count(), func.sum(case((CentrePackage.status == "verified", 1), else_=0))).where(
        CentrePackage.exam_id == exam.id, CentrePackage.mode == "online", CentrePackage.status != "superseded")).one()
    if total and done == total:
        enqueue(db, event="distribution", users=by_role(db, "EXAM_CONTROLLER"), title=f"All online centres verified",
                body=f"All {total} online centre packages for {exam.code} are verified — those centres are READY.",
                href="/distribution", category="distribution", dedupe_key=f"all_verified:{exam.code}")


def package_failed(db: Session, e: AuditLog) -> None:
    centre = _centre_by_code(db, e.details.get("centre", ""))
    if centre is not None:
        enqueue(db, event="verification_failed", users=centre_operators(db, {centre.id}), title="Package verification failed",
                body=f"Package {e.target} failed its hash/signature checks. Do not use it; the Exam Controller has been alerted.",
                href="/centre", category="distribution")
    enqueue(db, event="verification_failed", users=by_role(db, "EXAM_CONTROLLER"), title="Package verification failed",
            body=f"Package {e.target} ({e.details.get('centre', '')}) failed verification. Reissue it from Distribution.",
            href="/distribution", category="distribution")
    incident(db, e, text=f"Invalid package hash/signature reported for {e.target} ({e.details.get('centre', '')}).")


def capsules_issued(db: Session, e: AuditLog) -> None:
    exam = db.scalar(select(Exam).where(Exam.code == e.target))
    if exam is None:
        return
    caps = list(db.scalars(select(AuthorizationCapsule).where(AuthorizationCapsule.exam_id == exam.id,
                                                              AuthorizationCapsule.status == "active")))
    ops: dict[int, list[User]] = {}
    for u in centre_operators(db, {c.centre_id for c in caps}):
        ops.setdefault(u.centre_id, []).append(u)
    for c in caps:
        if c.centre_id in ops:
            enqueue(db, event="airlock_ready", users=ops[c.centre_id], title=f"AIRLOCK authorization ready: {exam.code}",
                    body=f"The AIRLOCK release authorization for {exam.code} is ready for your centre. Open the vault "
                         "while online to provision it. Nothing secret is sent by WhatsApp.",
                    href="/airlock", category="airlock", dedupe_key=f"airlock_ready:{c.code}")


def airlock_synced(db: Session, e: AuditLog) -> None:
    accepted = int(e.details.get("accepted") or 0)
    if accepted:
        enqueue(db, event="airlock_sync", users=by_role(db, "EXAM_CONTROLLER"), title=f"Offline centre reconnected: {e.target}",
                body=f"Offline centre {e.target} reconnected and synchronised {accepted} signed audit event(s).",
                href="/offline-vault", category="airlock")


def airlock_released(db: Session, e: AuditLog) -> None:
    cap = db.scalar(select(AuthorizationCapsule).where(AuthorizationCapsule.code == e.target))
    centre = db.get(Centre, cap.centre_id) if cap else None
    where = centre.code if centre else e.target
    enqueue(db, event="release_status", users=by_role(db, "EXAM_CONTROLLER"), title=f"AIRLOCK release: {where}",
            body=f"{e.action} at {where}.", href="/offline-vault", category="airlock")
    if centre is not None:
        enqueue(db, event="release_status", users=centre_operators(db, {centre.id}), title="AIRLOCK release recorded",
                body=f"{e.action} at your centre has been recorded by KAVACH.", href="/airlock", category="airlock")
    if e.severity == "critical":
        incident(db, e)


def capsule_revoked(db: Session, e: AuditLog) -> None:
    centre = _centre_by_code(db, e.details.get("centre", ""))
    if centre is not None:
        enqueue(db, event="release_status", users=centre_operators(db, {centre.id}), title="AIRLOCK authorization revoked",
                body=f"Release authorization {e.target} for your centre was revoked. Do not open the paper; wait for "
                     "instructions in the portal.", href="/airlock", category="airlock")
    incident(db, e)


def signin_failed(db: Session, e: AuditLog) -> None:
    since = now() - timedelta(minutes=15)
    fails = db.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.action == "Sign-in failed", AuditLog.actor == e.actor, AuditLog.timestamp >= since)) or 0
    if fails >= SIGNIN_FAILURES:  # this entry is already flushed, so it is counted
        incident(db, e, text=f"Suspicious access: repeated failed sign-ins for '{e.actor[:40]}' in 15 minutes.",
                 key=f"signin:{e.actor[:40]}", title="Security: suspicious sign-ins")


def trustline_security(db: Session, e: AuditLog) -> None:
    incident(db, e, key=f"trustline:{e.action}")


RULES: dict[str, Callable[[Session, AuditLog], None]] = {
    "Questions submitted for review": questions_submitted,
    "Questions approved": questions_reviewed,
    "Questions rejected": questions_reviewed,
    "Paper generated": paper_generated,
    "Paper regenerated": paper_generated,
    "Paper finalised": paper_finalised,
    "Centre packages built": packages_built,
    "Centre package reissued": package_reissued,
    "Centre package verified — centre READY": package_verified,
    "Centre package verification failed": package_failed,
    "AIRLOCK capsules issued": capsules_issued,
    "AIRLOCK audit synchronised": airlock_synced,
    "AIRLOCK paper released under dual custody": airlock_released,
    "AIRLOCK release outside policy window (device time)": airlock_released,
    "AIRLOCK capsule revoked": capsule_revoked,
    "Sign-in failed": signin_failed,
    "TRUSTLINE webhook signature rejected": trustline_security,
    "TRUSTLINE message from unregistered number": trustline_security,
    "TRUSTLINE decision by message refused": trustline_security,
    "TRUSTLINE centre query refused: wrong centre": trustline_security,
}


def on_audit_event(db: Session, e: AuditLog) -> None:
    if e.category == "forensics":
        return  # investigations stay inside the Audit Officer's portal
    rule = RULES.get(e.action)
    if rule is None and e.category == "security" and e.severity == "critical":
        rule = incident  # any other critical security event (wrong-centre access, voided round, rejected sync…)
    if rule is None:
        return
    pending = db.info.setdefault("trustline_pending", [])
    queued_before = len(pending)
    savepoint = db.get_bind().dialect.name == "postgresql"
    try:
        if savepoint:
            # Phase 12: in PostgreSQL a failed statement aborts the whole transaction, so a rule runs inside a
            # savepoint — if it fails, only its own changes roll back and the action being logged still commits.
            with db.begin_nested():
                rule(db, e)
        else:
            rule(db, e)
    except Exception:  # noqa: BLE001 — never let a notification break the action being logged
        if savepoint:
            del pending[queued_before:]  # rolled back with the savepoint: never try to send them
        logger.exception("TRUSTLINE rule failed for %r", e.action)
