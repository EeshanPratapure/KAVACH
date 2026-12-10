"""Phase 6: trustee 3-of-5 approval, Ed25519-signed decisions, replay/duplicate protection,
invalidation on change, rejection, notifications and audit history.

Tests in this file run in order and share one approval flow (module-scoped exam), the way a real
round progresses. The file name keeps it after the Phase 5 tests.
"""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from database import SessionLocal
from models import ApprovalRound, AuditLog, Notification, Paper, PaperQuestion, TrusteeDecision, User
from services import approvals as engine
from services import signing

EXAMS = "/api/exams"
API = "/api/approvals"


def future(days: int = 40) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def new_exam(client, name: str, centres: int = 3, finalise: bool = True) -> dict:
    setup = client.get(f"{EXAMS}/setup").json()
    online = [c["id"] for c in setup["centres"] if c["mode"] == "online"][: centres - 1]
    offline = [c["id"] for c in setup["centres"] if c["mode"] == "offline"][:1]
    r = client.post(EXAMS, json={"name": name, "exam_date": future(), "duration_minutes": 180,
                                 "topic_order": [t["id"] for t in setup["topics"]], "centre_ids": online + offline})
    assert r.status_code == 201, r.text
    exam = r.json()
    assert client.post(f"{EXAMS}/{exam['id']}/paper/generate").status_code == 200
    if finalise:
        assert client.post(f"{EXAMS}/{exam['id']}/paper/finalise").status_code == 200
    return exam


def status(client, exam) -> dict:
    r = client.get(f"{API}/exams/{exam['id']}")
    assert r.status_code == 200, r.text
    return r.json()


def review(client, auth, username: str, round_id: int):
    return client.post(f"{API}/rounds/{round_id}/review", headers=auth(username))


def decide(client, auth, username: str, round_id: int, decision: str = "approve", comment: str = "",
           token: str | None = None, package: str | None = None):
    pkg = review(client, auth, username, round_id)
    if token is None or package is None:
        assert pkg.status_code == 200, pkg.text
        body = pkg.json()
        token = token or body["review_token"]
        package = package or body["round"]["package_sha256"]
    return client.post(f"{API}/rounds/{round_id}/decision", headers=auth(username),
                       json={"decision": decision, "comment": comment, "package_sha256": package,
                             "review_token": token})


@pytest.fixture(scope="module")
def flow(client):
    """One exam submitted for approval: {"exam", "round_id", "package"}."""
    exam = new_exam(client, "Approval Flow Exam")
    r = client.post(f"{API}/exams/{exam['id']}/submit")
    assert r.status_code == 200, r.text
    cur = r.json()["current"]
    return {"exam": exam, "round_id": cur["id"], "package": cur["package_sha256"]}


# ---------- submission ----------

def test_draft_paper_cannot_be_submitted(client):
    exam = new_exam(client, "Draft only", finalise=False)
    r = client.post(f"{API}/exams/{exam['id']}/submit")
    assert r.status_code == 409 and "Finalise" in r.json()["detail"]


def test_submission_opens_a_round_bound_to_the_package_hash(client, flow):
    s = status(client, flow["exam"])
    cur = s["current"]
    assert s["paper_status"] == "pending_approval" and cur["status"] == "open"
    assert cur["required"] == 3 and cur["total_trustees"] == 5 and cur["round_no"] == 1
    assert len(cur["package_sha256"]) == 64 and cur["package_sha256"] != cur["paper_sha256"]
    assert cur["approvals"] == 0 and cur["decisions"] == []
    assert not s["can_submit"] and not s["eligible_for_distribution"]
    # The package covers every centre variant (3 centres) and recomputes the paper hash.
    with SessionLocal() as db:
        rnd = db.get(ApprovalRound, flow["round_id"])
        assert len(rnd.manifest["variants"]) == 3
        assert engine.package_hash(rnd.manifest) == rnd.package_sha256
    # Submitting again while open is refused; the paper is locked against edits.
    assert client.post(f"{API}/exams/{flow['exam']['id']}/submit").status_code == 409
    assert client.post(f"{EXAMS}/{flow['exam']['id']}/paper/reopen").status_code == 409


def test_trustees_are_notified_by_simulated_whatsapp(client, auth, flow):
    assert client.get("/api/notifications/status").json()["mode"] == "simulated"
    with SessionLocal() as db:
        notes = list(db.scalars(select(Notification).where(Notification.round_id == flow["round_id"],
                                                          Notification.event == "round_opened")))
    assert len(notes) == 5 and all(n.status == "simulated" and n.error == "Twilio not configured" for n in notes)
    assert all("never reply to this message with a decision" in n.body for n in notes)
    mine = client.get("/api/notifications/mine", headers=auth("trustee1")).json()
    assert any(n["event"] == "round_opened" and n["href"].endswith(str(flow["round_id"])) for n in mine)
    # A trustee's log shows only their own notices.
    log = client.get("/api/notifications", headers=auth("trustee1")).json()
    assert log and all(n["recipient"].startswith("T-1") for n in log)


# ---------- who may decide ----------

@pytest.mark.parametrize("username", ["controller", "admin", "auditor", "setter01", "centre.online"])
def test_only_trustees_can_review_or_decide(client, auth, flow, username):
    rid = flow["round_id"]
    assert review(client, auth, username, rid).status_code == 403
    r = client.post(f"{API}/rounds/{rid}/decision", headers=auth(username),
                    json={"decision": "approve", "comment": "", "package_sha256": flow["package"],
                          "review_token": "x" * 43})
    assert r.status_code == 403


def test_signed_out_is_401(anon, flow):
    assert anon.get(f"{API}/rounds").status_code == 401
    assert anon.post(f"{API}/rounds/{flow['round_id']}/review").status_code == 401


def test_oversight_roles_can_read_but_setters_cannot(client, auth, flow):
    for user in ("admin", "auditor"):
        assert client.get(f"{API}/rounds", headers=auth(user)).status_code == 200
        assert client.get(f"{API}/exams/{flow['exam']['id']}", headers=auth(user)).status_code == 200
    for user in ("setter01", "centre.online"):
        assert client.get(f"{API}/rounds", headers=auth(user)).status_code == 403


def test_trustees_see_no_other_decisions_while_open(client, auth, flow):
    r = client.get(f"{API}/rounds/{flow['round_id']}", headers=auth("trustee1")).json()
    assert r["decisions"] is None and r["approvals"] is None and r["can_decide"] is True
    assert client.get(f"{API}/rounds/{flow['round_id']}/verify", headers=auth("trustee1")).status_code == 403


def test_review_shows_the_full_paper_and_a_one_time_token(client, auth, flow):
    r = review(client, auth, "trustee1", flow["round_id"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["items"]) == 90 and len(body["variants"]) == 3 and len(body["review_token"]) >= 40
    assert body["round"]["package_sha256"] == flow["package"]
    assert "mapping" not in r.text and "order" not in body


# ---------- bad decisions ----------

def test_decision_needs_a_valid_token_and_the_reviewed_hash(client, auth, flow):
    rid = flow["round_id"]
    assert decide(client, auth, "trustee1", rid, token="not-a-real-token-" + "x" * 30,
                  package=flow["package"]).status_code == 403
    assert decide(client, auth, "trustee1", rid, package="0" * 64).status_code == 409
    # Another trustee's token is refused.
    other = review(client, auth, "trustee2", rid).json()["review_token"]
    assert decide(client, auth, "trustee1", rid, token=other, package=flow["package"]).status_code == 403


def test_review_token_cannot_be_replayed(client, auth, flow):
    with SessionLocal() as db:
        rnd = db.get(ApprovalRound, flow["round_id"])
        user = db.scalar(select(User).where(User.username == "trustee5"))
        token, _ = engine.issue_challenge(db, rnd, user)
        engine.consume_challenge(db, rnd, user, token)
        with pytest.raises(Exception) as err:
            engine.consume_challenge(db, rnd, user, token)
        assert getattr(err.value, "status_code", None) == 409
        db.rollback()


def test_self_approval_is_refused(client, auth, flow):
    """Whoever submitted the round can't approve it, even if they hold a trustee account.
    (trustee5 is avoided in API calls: test_roles changes its password.)"""
    with SessionLocal() as db:
        rnd = db.get(ApprovalRound, flow["round_id"])
        original = rnd.submitted_by_user_id
        rnd.submitted_by_user_id = db.scalar(select(User.id).where(User.username == "trustee4"))
        db.commit()
    try:
        r = review(client, auth, "trustee4", flow["round_id"])
        assert r.status_code == 403 and "submitted" in r.json()["detail"]
    finally:
        with SessionLocal() as db:
            db.get(ApprovalRound, flow["round_id"]).submitted_by_user_id = original
            db.commit()


def test_rejection_needs_a_reason(client, auth, flow):
    assert decide(client, auth, "trustee4", flow["round_id"], "reject", "no").status_code == 422


# ---------- 2 approvals stay pending, 3 approve ----------

def test_two_approvals_remain_pending(client, auth, flow):
    for user in ("trustee1", "trustee2"):
        r = decide(client, auth, user, flow["round_id"], comment=f"Checked by {user}")
        assert r.status_code == 200, r.text
        assert r.json()["outcome"] == "recorded"
    s = status(client, flow["exam"])
    assert s["paper_status"] == "pending_approval" and s["current"]["approvals"] == 2
    assert not s["eligible_for_distribution"]
    assert all(d["signature_valid"] for d in s["current"]["decisions"])
    # The controller sees each decision, read-only (no endpoint changes a decision).
    assert {d["trustee"]["code"] for d in s["current"]["decisions"]} == {"T-1", "T-2"}


def test_duplicate_approval_is_refused(client, auth, flow):
    r = review(client, auth, "trustee1", flow["round_id"])
    assert r.status_code == 409 and "already decided" in r.json()["detail"]
    with SessionLocal() as db:  # the database itself refuses a second row for the same trustee
        first = db.scalar(select(TrusteeDecision).where(TrusteeDecision.round_id == flow["round_id"]))
        db.add(TrusteeDecision(round_id=first.round_id, trustee_id=first.trustee_id, user_id=first.user_id,
                               decision="approve", comment="", package_sha256=first.package_sha256,
                               nonce="f" * 64, key_id=first.key_id, payload="{}", signature="00"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_third_approval_approves_the_paper(client, auth, flow):
    r = decide(client, auth, "trustee3", flow["round_id"], comment="All 90 questions checked.")
    assert r.status_code == 200, r.text
    assert r.json()["outcome"] == "approved"
    s = status(client, flow["exam"])
    assert s["paper_status"] == "approved" and s["current"] is None
    assert s["rounds"][0]["status"] == "approved" and s["rounds"][0]["approvals"] == 3
    assert s["eligible_for_distribution"] is True
    report = client.get(f"{API}/rounds/{flow['round_id']}/verify").json()
    assert report["valid_approvals"] == 3 and report["all_signatures_valid"] and report["package_ok"]


def test_closed_round_accepts_no_more_decisions(client, auth, flow):
    r = review(client, auth, "trustee4", flow["round_id"])
    assert r.status_code == 409 and "approved" in r.json()["detail"]
    # Approved papers are locked: no reopen, no withdraw.
    assert client.post(f"{EXAMS}/{flow['exam']['id']}/paper/reopen").status_code == 409
    assert client.post(f"{API}/exams/{flow['exam']['id']}/withdraw", json={}).status_code == 409
    # After closing, trustees can see every decision.
    t = client.get(f"{API}/rounds/{flow['round_id']}", headers=auth("trustee4")).json()
    assert t["approvals"] == 3 and len(t["decisions"]) == 3


# ---------- signatures ----------

def test_signatures_verify_with_the_trustees_public_keys(client, flow):
    keys = {k["trustee"]["code"]: k for k in client.get(f"{API}/public-keys").json()}
    assert len(keys) == 5
    with SessionLocal() as db:
        for d in db.scalars(select(TrusteeDecision).where(TrusteeDecision.round_id == flow["round_id"])):
            pub = keys[d.trustee.code]["public_key"]
            assert signing.verify(pub, d.payload, d.signature)
            assert not signing.verify(pub, d.payload.replace("approve", "reject"), d.signature)
    text = client.get(f"{API}/public-keys").text
    assert "private" not in text.lower()


def test_tampered_decision_fails_verification(client, flow):
    with SessionLocal() as db:
        d = db.scalar(select(TrusteeDecision).where(TrusteeDecision.round_id == flow["round_id"]))
        original_comment, original_sig = d.comment, d.signature
        d.comment = "edited after signing"
        db.commit()
    try:
        report = client.get(f"{API}/rounds/{flow['round_id']}/verify").json()
        bad = [c for c in report["decisions"] if not c["valid"]]
        assert len(bad) == 1 and "stored record differs from what was signed" in bad[0]["problems"]
        assert report["valid_approvals"] == 2 and not report["all_signatures_valid"]
        assert status(client, flow["exam"])["eligible_for_distribution"] is False
        with SessionLocal() as db:  # a forged signature is caught too
            d = db.scalar(select(TrusteeDecision).where(TrusteeDecision.round_id == flow["round_id"]))
            d.comment, d.signature = original_comment, "00" * 64
            db.commit()
        report = client.get(f"{API}/rounds/{flow['round_id']}/verify").json()
        assert report["valid_approvals"] == 2
        assert any("Ed25519 signature is invalid" in c["problems"] for c in report["decisions"])
    finally:
        with SessionLocal() as db:
            d = db.scalar(select(TrusteeDecision).where(TrusteeDecision.round_id == flow["round_id"]))
            d.comment, d.signature = original_comment, original_sig
            db.commit()
    assert status(client, flow["exam"])["eligible_for_distribution"] is True


def test_exam_with_approval_history_cannot_be_deleted(client, flow):
    assert client.delete(f"{EXAMS}/{flow['exam']['id']}").status_code == 409


# ---------- modification invalidates approvals ----------

def test_modified_paper_voids_the_round_and_needs_new_approvals(client, auth):
    exam = new_exam(client, "Tamper Exam")
    cur = client.post(f"{API}/exams/{exam['id']}/submit").json()["current"]
    assert decide(client, auth, "trustee1", cur["id"], comment="ok").status_code == 200
    with SessionLocal() as db:  # someone edits a question directly in the database
        paper = db.scalar(select(Paper).where(Paper.exam_id == exam["id"]))
        item = db.scalar(select(PaperQuestion).where(PaperQuestion.paper_id == paper.id, PaperQuestion.position == 1))
        item.snapshot = {**item.snapshot, "text": item.snapshot["text"] + " (edited)"}
        db.commit()
    r = review(client, auth, "trustee2", cur["id"])
    assert r.status_code == 409 and "voided" in r.json()["detail"]
    s = status(client, exam)
    assert s["paper_status"] == "finalised" and s["rounds"][0]["status"] == "invalidated"
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.action == "Approval round voided: paper changed",
                                                AuditLog.target == cur["code"], AuditLog.severity == "critical"))
    # The changed content no longer matches its finalised hash: it must be reopened and finalised again.
    assert client.post(f"{API}/exams/{exam['id']}/submit").status_code == 409
    assert client.post(f"{EXAMS}/{exam['id']}/paper/reopen").status_code == 200
    assert client.post(f"{EXAMS}/{exam['id']}/paper/finalise").status_code == 200
    s = client.post(f"{API}/exams/{exam['id']}/submit").json()
    assert s["current"]["round_no"] == 2 and s["current"]["approvals"] == 0
    assert s["current"]["package_sha256"] != cur["package_sha256"]
    # trustee1's old approval doesn't carry over: they must decide again in the new round.
    assert s["current"]["decisions"] == []
    assert review(client, auth, "trustee1", s["current"]["id"]).status_code == 200


# ---------- rejection ----------

def test_rejection_stops_release_and_notifies_the_controller(client, auth):
    exam = new_exam(client, "Reject Exam")
    cur = client.post(f"{API}/exams/{exam['id']}/submit").json()["current"]
    assert decide(client, auth, "trustee1", cur["id"], comment="fine").status_code == 200
    r = decide(client, auth, "trustee4", cur["id"], "reject", "Question 12 has two correct options.")
    assert r.status_code == 200 and r.json()["outcome"] == "rejected"
    s = status(client, exam)
    assert s["paper_status"] == "rejected" and s["rounds"][0]["status"] == "rejected"
    assert "two correct options" in s["rounds"][0]["closed_reason"]
    assert not s["eligible_for_distribution"] and s["can_submit"]
    assert review(client, auth, "trustee2", cur["id"]).status_code == 409  # round closed
    inbox = client.get("/api/notifications/mine").json()  # the controller's inbox
    assert any(n["event"] == "decision" and "rejected" in n["title"] and "two correct options" in n["body"]
               for n in inbox)
    # The controller can reopen the rejected paper to fix it.
    assert client.post(f"{EXAMS}/{exam['id']}/paper/reopen").status_code == 200


def test_withdraw_closes_the_round(client, auth):
    exam = new_exam(client, "Withdraw Exam")
    cur = client.post(f"{API}/exams/{exam['id']}/submit").json()["current"]
    s = client.post(f"{API}/exams/{exam['id']}/withdraw", json={"reason": "Wrong date"}).json()
    assert s["paper_status"] == "finalised" and s["rounds"][0]["status"] == "withdrawn"
    assert review(client, auth, "trustee1", cur["id"]).status_code == 409
    assert client.post(f"{API}/exams/{exam['id']}/withdraw", json={}).status_code == 409


# ---------- history ----------

def test_trustee_overview_counts_only_undecided_open_rounds(client, auth):
    awaiting = {u: client.get("/api/trustee/overview", headers=auth(u)).json()["papers_awaiting"]
                for u in ("trustee1", "trustee3")}
    # Open rounds now: the tamper exam's round 2 (nobody decided yet).
    assert awaiting == {"trustee1": 1, "trustee3": 1}


def test_approval_history_is_audited(client):
    with SessionLocal() as db:
        rows = list(db.scalars(select(AuditLog).where(AuditLog.category == "approval")))
    actions = {r.action for r in rows}
    assert {"Paper submitted for trustee approval", "Paper opened for trustee review", "Paper approved by trustee",
            "Paper rejected by trustee", "Paper approved for release", "Approval round withdrawn",
            "Approval signatures verified"} <= actions
    approved = [r for r in rows if r.action == "Paper approved by trustee"]
    assert all(r.actor.endswith("(Trustee)") and len(r.details["package_sha256"]) == 64 for r in approved)
    chain = client.get("/api/audit/verify")
    if chain.status_code == 200:
        assert chain.json().get("intact", True)


def test_rounds_list_shows_history(client):
    rounds = client.get(f"{API}/rounds").json()
    assert {r["status"] for r in rounds} >= {"approved", "rejected", "withdrawn", "invalidated", "open"}
