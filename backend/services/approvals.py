"""Trustee approval engine (Phase 6): 3 of 5 distinct trustees release a paper.

Flow
1. The Exam Controller submits a finalised paper. A new approval round records the SHA-256 of the
   canonical examination package (master paper hash + exam details + every centre variant's ID and
   DNA fingerprint) and the paper moves to "pending_approval".
2. A trustee opens the paper for review and receives a one-time review token (bound to that user
   and round, expires, consumed on use).
3. The trustee approves or rejects with a comment, quoting the package hash they reviewed. The
   backend checks the paper is unchanged, then stores a decision signed with that trustee's Ed25519
   key. One decision per trustee per round (unique constraint).
4. Any rejection closes the round: the paper is "rejected" and the controller is notified.
   When at least 3 approvals verify (signature, key, package hash, distinct trustees) the paper
   becomes "approved" — the only state Centre Distribution (Phase 7) will accept.
5. If the paper changes in any way, the package hash no longer matches: the round is voided and
   a new round (new approvals) is required.
"""

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config import settings
from models import ApprovalRound, Exam, Paper, ReviewChallenge, Trustee, TrusteeDecision, User
from services import paper_generator as gen
from services import signing
from utils import constants as C
from utils.hashing import canonical_json, sha256_hex

DECISIONS = ("approve", "reject")
MIN_REJECT_COMMENT = 10


def now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


# ---------- the canonical examination package ----------

def package_manifest(paper: Paper, exam: Exam) -> dict:
    """Everything trustees approve, in canonical form. The paper hash is RECOMPUTED from the stored
    questions (not copied from the paper row), so any edit to the content changes this manifest.
    Contains no answers in clear and no Paper DNA mapping — only each variant's fingerprint."""
    return {
        "type": "KAVACH-EXAM-PACKAGE",
        "v": 1,
        "exam": {
            "code": exam.code,
            "name": exam.name,
            "date": gen.as_utc(exam.exam_date).isoformat(),
            "duration_minutes": exam.duration_minutes,
            "instructions_sha256": sha256_hex(exam.instructions or ""),
            "topic_order": list(exam.topic_order),
        },
        "paper": {
            "code": paper.code,
            "version": paper.version,
            "sha256": gen.paper_hash(paper, exam),
            "questions": len(paper.items),
        },
        "variants": [
            {"code": v.code, "centre": v.centre.code, "mode": v.centre.mode, "fingerprint": v.fingerprint}
            for v in sorted(paper.variants, key=lambda v: v.code)
        ],
    }


def package_hash(manifest: dict) -> str:
    return sha256_hex(canonical_json(manifest))


def integrity(paper: Paper, exam: Exam, rnd: ApprovalRound) -> dict:
    """Is the paper still exactly what this round was opened for?"""
    current = package_hash(package_manifest(paper, exam))
    return {
        "current_package_sha256": current,
        "package_ok": current == rnd.package_sha256,
        "paper_ok": paper.sha256 == rnd.paper_sha256 == gen.paper_hash(paper, exam),
    }


# ---------- rounds ----------

def latest_round(paper: Paper) -> ApprovalRound | None:
    return max(paper.rounds, key=lambda r: r.round_no) if paper.rounds else None


def open_round(db: Session, paper: Paper, exam: Exam, user: User) -> ApprovalRound:
    if paper.status not in ("finalised", "rejected"):
        reason = {"draft": "Finalise the paper first.",
                  "pending_approval": "An approval round is already open.",
                  "approved": "The paper is already approved."}.get(paper.status, f"Status is {paper.status}.")
        raise HTTPException(409, f"This paper can't be submitted for approval. {reason}")
    if not paper.variants or len(paper.variants) != len(exam.centres):
        raise HTTPException(409, "The centre variants don't match the exam's centres. Reopen and finalise again.")
    if paper.sha256 != gen.paper_hash(paper, exam):
        raise HTTPException(409, "The paper content no longer matches the hash fixed when it was finalised. "
                                 "Reopen and finalise it again.")
    manifest = package_manifest(paper, exam)
    number = (db.scalar(select(func.max(ApprovalRound.round_no)).where(ApprovalRound.paper_id == paper.id)) or 0) + 1
    rnd = ApprovalRound(
        code=f"{paper.code}-R{number}", paper_id=paper.id, round_no=number, status="open",
        required=C.MIN_TRUSTEE_APPROVALS, paper_sha256=paper.sha256, package_sha256=package_hash(manifest),
        manifest=manifest, submitted_by=f"{user.full_name} ({user.username})", submitted_by_user_id=user.id,
        submitted_at=now(),
    )
    db.add(rnd)
    paper.status, paper.approved_at = "pending_approval", None
    db.flush()
    return rnd


def close_round(rnd: ApprovalRound, status: str, reason: str) -> None:
    rnd.status, rnd.closed_at, rnd.closed_reason = status, now(), reason


def withdraw(rnd: ApprovalRound, paper: Paper, reason: str) -> None:
    if rnd.status != "open":
        raise HTTPException(409, "Only an open approval round can be withdrawn.")
    close_round(rnd, "withdrawn", reason)
    paper.status = "finalised"


def invalidate(rnd: ApprovalRound, paper: Paper, reason: str) -> None:
    """The paper changed after submission: every decision in the round is void."""
    close_round(rnd, "invalidated", reason)
    paper.status, paper.approved_at = "finalised", None


# ---------- review challenge (replay protection) ----------

def issue_challenge(db: Session, rnd: ApprovalRound, user: User) -> tuple[str, datetime]:
    """A fresh single-use token for this user and round. Older unused tokens are discarded."""
    for old in db.scalars(select(ReviewChallenge).where(
            ReviewChallenge.user_id == user.id, ReviewChallenge.round_id == rnd.id,
            ReviewChallenge.used_at.is_(None))):
        db.delete(old)
    token = secrets.token_urlsafe(32)
    expires = now() + timedelta(minutes=settings.review_challenge_minutes)
    db.add(ReviewChallenge(token_hash=sha256_hex(token), user_id=user.id, round_id=rnd.id,
                           issued_at=now(), expires_at=expires))
    db.flush()
    return token, expires


def consume_challenge(db: Session, rnd: ApprovalRound, user: User, token: str) -> str:
    """Return the nonce to sign, or raise 403. A token works once, for one user and one round."""
    row = db.scalar(select(ReviewChallenge).where(ReviewChallenge.token_hash == sha256_hex(token or "")))
    if row is None or row.user_id != user.id or row.round_id != rnd.id:
        raise HTTPException(403, "This decision has no valid review token. Open the paper for review again.")
    if row.used_at is not None:
        raise HTTPException(409, "This review token was already used — a decision can't be replayed.")
    if signing.as_utc(row.expires_at) < now():
        raise HTTPException(403, "Your review session expired. Open the paper for review again.")
    row.used_at = now()
    return row.token_hash


# ---------- decisions ----------

def _trustee_for(user: User) -> Trustee:
    if user.trustee is None or user.role.code != "TRUSTEE":
        raise HTTPException(403, "Only an authenticated trustee account can decide on a paper.")
    return user.trustee


def check_can_decide(db: Session, rnd: ApprovalRound, user: User) -> Trustee:
    trustee = _trustee_for(user)
    if rnd.status != "open":
        raise HTTPException(409, f"This approval round is {rnd.status}; it no longer accepts decisions.")
    if rnd.submitted_by_user_id == user.id:
        raise HTTPException(403, "You submitted this paper, so you can't approve it.")
    if db.scalar(select(TrusteeDecision.id).where(TrusteeDecision.round_id == rnd.id,
                                                  TrusteeDecision.trustee_id == trustee.id)):
        raise HTTPException(409, f"Trustee {trustee.code} has already decided in round {rnd.code}.")
    return trustee


def record_decision(db: Session, rnd: ApprovalRound, paper: Paper, exam: Exam, user: User, *,
                    decision: str, comment: str, package_sha256: str, token: str) -> TrusteeDecision:
    """Validate, sign and store one decision, then update the round. Caller has already checked
    integrity() and runs this inside one transaction."""
    trustee = check_can_decide(db, rnd, user)
    if decision not in DECISIONS:
        raise HTTPException(422, "Decision must be 'approve' or 'reject'.")
    comment = (comment or "").strip()
    if decision == "reject" and len(comment) < MIN_REJECT_COMMENT:
        raise HTTPException(422, f"Explain the rejection (at least {MIN_REJECT_COMMENT} characters) so the "
                                 "Exam Controller can act on it.")
    if package_sha256 != rnd.package_sha256:
        raise HTTPException(409, "The package hash you reviewed doesn't match this round. Reload the paper.")
    nonce = consume_challenge(db, rnd, user, token)

    decided_at = now()
    payload = signing.decision_payload(
        round_code=rnd.code, paper_code=paper.code, exam_code=exam.code, package_sha256=rnd.package_sha256,
        trustee_code=trustee.code, username=user.username, decision=decision, comment=comment,
        decided_at=decided_at, nonce=nonce)
    try:
        signature, kid = signing.sign(trustee, payload)
    except RuntimeError as exc:
        raise HTTPException(500, f"Your decision was not recorded: {exc}") from exc
    row = TrusteeDecision(round_id=rnd.id, trustee_id=trustee.id, user_id=user.id, decision=decision,
                          comment=comment, package_sha256=rnd.package_sha256, nonce=nonce, decided_at=decided_at,
                          algorithm=signing.ALGORITHM, key_id=kid, payload=payload, signature=signature)
    db.add(row)
    db.flush()
    db.refresh(rnd)

    if decision == "reject":
        close_round(rnd, "rejected", f"Rejected by {trustee.code}: {comment}")
        paper.status, paper.approved_at = "rejected", None
    else:
        report = verify_round(db, rnd, paper, exam)
        if report["valid_approvals"] >= rnd.required:
            close_round(rnd, "approved", f"{report['valid_approvals']} verified trustee approvals.")
            paper.status, paper.approved_at = "approved", now()
    return row


# ---------- verification ----------

def verify_decision(d: TrusteeDecision, rnd: ApprovalRound, paper: Paper, exam: Exam,
                    users: dict[int, User]) -> dict:
    """Re-check one decision from its stored fields. Every problem found is listed."""
    problems: list[str] = []
    trustee = d.trustee
    user = users.get(d.user_id)
    if user is None or user.trustee_id != d.trustee_id or user.role.code != "TRUSTEE":
        problems.append("decided by an account that is not this trustee")
    rebuilt = signing.decision_payload(
        round_code=rnd.code, paper_code=paper.code, exam_code=exam.code, package_sha256=d.package_sha256,
        trustee_code=trustee.code, username=user.username if user else "?", decision=d.decision,
        comment=d.comment, decided_at=d.decided_at, nonce=d.nonce)
    if rebuilt != d.payload:
        problems.append("stored record differs from what was signed")
    key_ok = bool(trustee.public_key) and signing.key_id(trustee.public_key) == d.key_id
    if not key_ok:
        problems.append("signing key doesn't match the trustee's registered key")
    signature_ok = key_ok and signing.verify(trustee.public_key, rebuilt, d.signature)
    if not signature_ok:
        problems.append("Ed25519 signature is invalid")
    hash_ok = d.package_sha256 == rnd.package_sha256
    if not hash_ok:
        problems.append("approved a different package hash")
    return {"decision_id": d.id, "trustee": trustee.code, "decision": d.decision,
            "signature_valid": signature_ok, "hash_matches": hash_ok, "valid": not problems,
            "problems": problems}


def verify_round(db: Session, rnd: ApprovalRound, paper: Paper, exam: Exam) -> dict:
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_([d.user_id for d in rnd.decisions])))}
    checks = [verify_decision(d, rnd, paper, exam, users) for d in rnd.decisions]
    distinct = {c["trustee"] for c in checks if c["valid"] and c["decision"] == "approve"}
    state = integrity(paper, exam, rnd)
    return {
        "round": rnd.code,
        "package_sha256": rnd.package_sha256,
        **state,
        "decisions": checks,
        "valid_approvals": len(distinct) if state["package_ok"] and state["paper_ok"] else 0,
        "required": rnd.required,
        "all_signatures_valid": all(c["valid"] for c in checks),
    }


def release_eligible(db: Session, paper: Paper, exam: Exam) -> bool:
    """True only for an approved paper whose approving round still verifies — the gate the Centre
    Distribution phase will use."""
    rnd = latest_round(paper)
    if paper.status != "approved" or rnd is None or rnd.status != "approved":
        return False
    report = verify_round(db, rnd, paper, exam)
    return report["valid_approvals"] >= rnd.required
