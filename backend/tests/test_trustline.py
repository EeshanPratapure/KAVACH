"""Phase 11: KAVACH TRUSTLINE — WhatsApp notifications, webhooks and read-only commands.

The first tests run in mock mode (Twilio not configured, as in every other test module). The rest use
a module-scoped "live" setup: Twilio settings filled with test values, httpx.post replaced by a fake
Twilio API (no network), messages delivered synchronously, and webhooks signed exactly as Twilio
signs them (HMAC-SHA1 of the public URL + sorted form fields).
"""

import re

import httpx
import pytest
from sqlalchemy import func, select

from config import settings
from database import SessionLocal
from models import (AuditLog, AuthorizationCapsule, Notification, Question, TrusteeDecision, TrustlineEvent,
                    User)
from services import trustline as tl
from services.audit import log_event
from services.trustline_providers import twilio_signature
from tests.test_roles import new_question
from tests.test_trustee_approval import decide, future
from utils.hashing import sha256_hex

API = "/api/trustline"
PUBLIC = "https://kavach-trustline.test"
TOKEN = "test-auth-token-not-real"
NUMBERS = {"controller": "+15550000001", "setter01": "+15550000002", "trustee1": "+15550000011",
           "trustee2": "+15550000012", "trustee3": "+15550000013", "centre.online": "+15550000021",
           "centre.offline": "+15550000022", "auditor": "+15550000031", "admin": "+15550000041"}
STRANGER = "+15559999999"


def inbox(client, auth, username: str) -> list[dict]:
    return client.get("/api/notifications/mine", headers=auth(username)).json()


def messages_for(username: str, event: str | None = None) -> list[Notification]:
    with SessionLocal() as db:
        uid = db.scalar(select(User.id).where(User.username == username))
        q = select(Notification).where(Notification.user_id == uid)
        if event:
            q = q.where(Notification.event == event)
        return list(db.scalars(q.order_by(Notification.id)))


# ---------- mock mode (Twilio not configured) ----------

def test_mock_mode_is_labelled_and_needs_no_credentials(client, auth):
    s = client.get(f"{API}/status").json()
    assert s["provider"] == "mock" and s["live"] is False and "Simulated" in s["detail"]
    assert s["webhook"]["enabled"] is False and s["can_manage"] is False and s["can_remind"] is True
    assert client.get(f"{API}/status", headers=auth("admin")).json()["can_manage"] is True


@pytest.mark.parametrize("username", ["setter01", "trustee1", "centre.online"])
def test_trustline_portal_is_for_oversight_roles_only(client, auth, username):
    h = auth(username)
    assert client.get(f"{API}/status", headers=h).status_code == 403
    assert client.get(f"{API}/messages", headers=h).status_code == 403
    assert client.post(f"{API}/simulate", headers=h, json={"text": "STATUS"}).status_code == 403
    assert client.post(f"{API}/test", headers=h, json={}).status_code == 403


def test_test_messages_are_admin_only_and_simulated_in_mock_mode(client, auth):
    assert client.post(f"{API}/test", json={}).status_code == 403  # controller
    assert client.post(f"{API}/test", headers=auth("auditor"), json={}).status_code == 403
    r = client.post(f"{API}/test", headers=auth("admin"), json={})
    assert r.status_code == 201 and r.json()["status"] == "simulated" and r.json()["provider"] == "mock"
    assert client.post(f"{API}/test", headers=auth("admin"), json={"user_id": 999999}).status_code == 404


def test_webhooks_are_off_in_mock_mode(anon):
    for path in ("/webhook/inbound", "/webhook/status"):
        assert anon.post(API + path, data={"MessageSid": "SM1", "Body": "STATUS"}).status_code == 503


def test_simulated_commands_use_the_callers_own_permissions(client, auth):
    r = client.post(f"{API}/simulate", json={"text": "help"}).json()
    assert r["simulated"] and r["command"] == "HELP" and "PENDING APPROVALS" in r["reply"]
    r = client.post(f"{API}/simulate", json={"text": "approve KVP-2027-001"}).json()
    assert r["outcome"] == "decision_refused" and "only in the" in r["reply"]
    r = client.post(f"{API}/simulate", headers=auth("auditor"), json={"text": "centre status"}).json()
    assert r["command"] == "CENTRE STATUS" and r["outcome"] == "answered"


def test_setter_and_controller_get_question_notices(client, auth):
    q = new_question(client, auth, "setter01", "TRUSTLINE check: which gas do plants absorb for photosynthesis?").json()
    sub = client.post("/api/questions/review", headers=auth("setter01"), json={"ids": [q["id"]], "action": "submit"})
    assert sub.status_code == 200 and sub.json()["updated"], sub.text
    mine = messages_for("setter01", "question_submitted")
    assert mine and q["code"] in mine[-1].body and mine[-1].status == "simulated"
    assert any(n.event == "review_pending" for n in messages_for("controller"))
    rej = client.post("/api/questions/review", json={"ids": [q["id"]], "action": "reject", "note": "Add units"})
    assert rej.status_code == 200
    note = messages_for("setter01", "question_rejected")[-1]
    assert q["code"] in note.body and "Add units" in note.body and "/setter/questions" in note.body
    assert any(n["title"] == "Questions need correction" for n in inbox(client, auth, "setter01"))
    # Only codes travel: never the question itself.
    assert "photosynthesis" not in note.body


def test_a_failing_rule_never_blocks_the_action(client, auth, monkeypatch):
    import services.trustline_rules as rules

    def boom(db, e):
        raise RuntimeError("provider exploded")

    monkeypatch.setitem(rules.RULES, "Questions submitted for review", boom)
    q = new_question(client, auth, "setter01", "TRUSTLINE check: what is the boiling point of water at sea level?").json()
    r = client.post("/api/questions/review", headers=auth("setter01"), json={"ids": [q["id"]], "action": "submit"})
    assert r.status_code == 200 and r.json()["updated"][0]["status"] == "pending"


def test_suspicious_sign_ins_alert_the_audit_officer(anon):
    for _ in range(5):
        anon.post("/api/auth/login", json={"username": "ghost.trustline", "password": "wrong-password-1"})
    incidents = messages_for("auditor", "incident")
    assert any("ghost.trustline" in n.body and n.category == "security" for n in incidents)
    assert any("ghost.trustline" in n.body for n in messages_for("admin", "incident"))


def test_incidents_are_hidden_from_the_controller(client, auth):
    assert client.get(f"{API}/messages", params={"view": "incidents"}).status_code == 403
    assert all(m["category"] != "security" for m in client.get(f"{API}/messages", params={"limit": 100}).json())
    assert all("ghost.trustline" not in n["body"] for n in client.get("/api/notifications", params={"limit": 500}).json())
    seen = client.get(f"{API}/messages", headers=auth("auditor"), params={"view": "incidents"}).json()
    assert any("ghost.trustline" in m["body"] for m in seen)


def test_airlock_notices_follow_capsules_and_syncs():
    """Offline centres hear when their AIRLOCK authorization is ready (capsules issued by
    test_airlock.py in a full run); controllers hear when an offline centre reconnects and syncs."""
    with SessionLocal() as db:
        offline = db.scalar(select(User).where(User.username == "centre.offline"))
        before = len(messages_for("controller", "airlock_sync"))
        log_event(db, category="distribution", action="AIRLOCK audit synchronised", actor="AIRLOCK test",
                  target=offline.centre.code, details={"accepted": 2, "duplicates": 0, "server_seq": 2})
        log_event(db, category="distribution", action="AIRLOCK audit synchronised", actor="AIRLOCK test",
                  target=offline.centre.code, details={"accepted": 0, "duplicates": 3, "server_seq": 2})
        caps = list(db.scalars(select(AuthorizationCapsule)))
    syncs = messages_for("controller", "airlock_sync")[before:]
    assert len(syncs) == 1 and offline.centre.code in syncs[0].body  # a sync with nothing new is not announced
    assert "synchronised 2" in syncs[0].body
    if not caps:
        pytest.skip("No AIRLOCK capsule in this run (run the whole suite to include test_airlock.py)")
    with SessionLocal() as db:
        for cap in caps:
            ops = list(db.scalars(select(User).where(User.centre_id == cap.centre_id)))
            notes = list(db.scalars(select(Notification).where(Notification.dedupe_key.like(f"airlock_ready:{cap.code}:%"))))
            assert {n.user_id for n in notes} == {u.id for u in ops if u.role.code == "CENTRE_OPERATOR"}
            assert notes and all("/airlock" in n.body and "Nothing secret is sent" in n.body for n in notes)


# ---------- live mode: fake Twilio, signed webhooks ----------

class FakeTwilio:
    def __init__(self):
        self.calls: list[dict] = []
        self.replies: list[tuple[int, dict]] = []  # queued non-default answers

    def __call__(self, url, data=None, auth=None, timeout=None):
        self.calls.append({"url": url, **data})
        code, body = self.replies.pop(0) if self.replies else (201, {"sid": f"SM{len(self.calls):032d}", "status": "queued"})
        return httpx.Response(code, json=body, request=httpx.Request("POST", url))


@pytest.fixture(scope="module")
def live():
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(settings, "twilio_account_sid", "AC" + "0" * 32)
        mp.setattr(settings, "twilio_auth_token", TOKEN)
        mp.setattr(settings, "twilio_whatsapp_from", "whatsapp:+14155238886")
        mp.setattr(settings, "trustline_numbers", ",".join(f"{u}={n}" for u, n in NUMBERS.items()))
        mp.setattr(settings, "trustline_public_url", PUBLIC)
        fake = FakeTwilio()
        mp.setattr(httpx, "post", fake)
        mp.setattr(tl, "dispatcher", tl.deliver)  # send right after commit, in the test's thread
        yield fake


def signed(anon, path: str, form: dict, good: bool = True):
    sig = twilio_signature(TOKEN, PUBLIC + API + path, form) if good else "AAAAnot-a-signature"
    return anon.post(API + path, data=form, headers={"X-Twilio-Signature": sig})


_sid = iter(range(1, 10_000))


def text(anon, number: str, body: str, sid: str | None = None):
    form = {"MessageSid": sid or f"SMIN{next(_sid):028d}", "From": f"whatsapp:{number}", "To": "whatsapp:+14155238886",
            "Body": body}
    r = signed(anon, "/webhook/inbound", form)
    assert r.status_code == 200, r.text
    m = re.search(r"<Message>(.*)</Message>", r.text, re.S)
    return m.group(1) if m else ""


@pytest.fixture(scope="module")
def flow(client, auth, live):
    """An exam at one online and one offline centre, submitted for approval, with real-mode delivery."""
    setup = client.get("/api/exams/setup").json()
    with SessionLocal() as db:
        centres = [db.scalar(select(User.centre_id).where(User.username == u)) for u in ("centre.online", "centre.offline")]
    r = client.post("/api/exams", json={"name": "TRUSTLINE Flow Exam", "exam_date": future(), "duration_minutes": 180,
                                        "topic_order": [t["id"] for t in setup["topics"]], "centre_ids": centres})
    assert r.status_code == 201, r.text
    exam = r.json()
    assert client.post(f"/api/exams/{exam['id']}/paper/generate").status_code == 200
    assert client.post(f"/api/exams/{exam['id']}/paper/finalise").status_code == 200
    sub = client.post(f"/api/approvals/exams/{exam['id']}/submit")
    assert sub.status_code == 200, sub.text
    paper = client.get(f"/api/exams/{exam['id']}/paper").json()
    return {"exam": exam, "round_id": sub.json()["current"]["id"], "round": sub.json()["current"], "paper": paper}


def test_live_status_reports_twilio_and_webhooks(client, live):
    s = client.get(f"{API}/status").json()
    assert s["provider"] == "twilio" and s["live"] and s["webhook"]["enabled"] and s["webhook"]["receipts_enabled"]
    assert s["configured_recipients"] == len(NUMBERS)


def test_paper_events_reach_the_controller_and_trustees_by_whatsapp(client, live, flow):
    gen = messages_for("controller", "paper_generated")[-1]
    fin = messages_for("controller", "paper_finalised")[-1]
    assert gen.status == "sent" and gen.provider == "twilio" and gen.provider_sid.startswith("SM")
    assert flow["paper"]["code"] in fin.body and "Submit it for trustee approval" in fin.body
    opened = messages_for("trustee1", "round_opened")[-1]
    assert opened.status == "sent" and "/trustee" in opened.body and flow["round"]["code"] in opened.body
    sent_to = {c["To"] for c in live.calls}
    assert {"whatsapp:" + NUMBERS[u] for u in ("controller", "trustee1", "trustee2", "trustee3")} <= sent_to
    assert all(c["From"] == "whatsapp:+14155238886" and c["StatusCallback"] == PUBLIC + API + "/webhook/status"
               for c in live.calls)
    # Trustees without a number still get the in-app notice, labelled simulated.
    assert messages_for("trustee4", "round_opened")[-1].status == "simulated"


def test_whatsapp_cannot_approve_a_paper(client, auth, anon, live, flow):
    with SessionLocal() as db:
        before = db.scalar(select(func.count()).select_from(TrusteeDecision)
                           .where(TrusteeDecision.round_id == flow["round_id"]))
    for word in ("APPROVE", "approve " + flow["round"]["code"], "YES", "Reject"):
        reply = text(anon, NUMBERS["trustee1"], word)
        assert "cannot approve" in reply and "/trustee" in reply
    with SessionLocal() as db:
        after = db.scalar(select(func.count()).select_from(TrusteeDecision)
                          .where(TrusteeDecision.round_id == flow["round_id"]))
        refused = db.scalar(select(func.count()).select_from(AuditLog)
                            .where(AuditLog.action == "TRUSTLINE decision by message refused"))
    assert before == after == 0 and refused >= 4
    assert client.get(f"/api/approvals/rounds/{flow['round_id']}").json()["status"] == "open"


def test_trustee_commands_show_their_own_tasks(anon, live, flow):
    tasks = text(anon, NUMBERS["trustee1"], "my tasks")
    assert flow["round"]["code"] in tasks and "only in the portal" in tasks
    pending = text(anon, NUMBERS["trustee1"], "PENDING APPROVALS")
    assert flow["round"]["code"] in pending and "awaiting your decision" in pending
    assert "0/3 approvals" in pending


def test_three_signed_portal_approvals_still_release_the_paper(client, auth, live, flow):
    for t in ("trustee1", "trustee2", "trustee3"):
        r = decide(client, auth, t, flow["round_id"])
        assert r.status_code == 200, r.text
    assert client.get(f"/api/approvals/rounds/{flow['round_id']}").json()["status"] == "approved"
    closed = messages_for("controller", "round_closed")[-1]
    assert "reached 3 verified trustee approvals" in closed.body and closed.status == "sent"


def test_packages_ready_and_verification_alerts(client, auth, live, flow):
    exam_id = flow["exam"]["id"]
    r = client.post(f"/api/distribution/exams/{exam_id}/packages", json={})
    assert r.status_code == 200 and r.json()["created"] == 2, r.text
    online = messages_for("centre.online", "package_ready")[-1]
    offline = messages_for("centre.offline", "package_ready")[-1]
    assert online.status == "sent" and "download and verify" in online.body and "/centre" in online.body
    assert "AIRLOCK pre-provisioning" in offline.body and "/airlock" in offline.body
    assert messages_for("controller", "distribution")[-1].body.count("sealed package") == 1
    # Rebuilding skips existing packages and sends nothing twice.
    client.post(f"/api/distribution/exams/{exam_id}/packages", json={})
    assert len([n for n in messages_for("centre.online", "package_ready") if n.body == online.body]) == 1

    h = auth("centre.online")
    pkg = client.get("/api/centre/packages", headers=h).json()["packages"][0]
    blob = client.get(f"/api/centre/packages/{pkg['id']}/file", headers=h).content
    bad = client.post(f"/api/centre/packages/{pkg['id']}/verify", headers=h,
                      json={"ciphertext_sha256": sha256_hex(blob + b"x"), "size": len(blob), "client_signature": "valid"})
    assert bad.json()["ok"] is False
    assert "failed its hash/signature checks" in messages_for("centre.online", "verification_failed")[-1].body
    assert any("Invalid package hash/signature" in n.body for n in messages_for("auditor", "incident"))
    good = client.post(f"/api/centre/packages/{pkg['id']}/verify", headers=h,
                       json={"ciphertext_sha256": sha256_hex(blob), "size": len(blob), "client_signature": "valid"})
    assert good.json()["ok"] is True
    done = [n for n in messages_for("controller", "distribution") if "All 1 online centre" in n.body]
    assert len(done) == 1 and flow["exam"]["code"] in done[0].body


def test_centre_status_is_isolated_per_centre(anon, live, flow):
    with SessionLocal() as db:
        own = db.scalar(select(User).where(User.username == "centre.online")).centre.code
        other = db.scalar(select(User).where(User.username == "centre.offline")).centre.code
    reply = text(anon, NUMBERS["centre.online"], "CENTRE STATUS")
    assert own in reply and "verified" in reply and other not in reply
    assert "only ask about your own centre" in text(anon, NUMBERS["centre.online"], f"centre status {other}")
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.action == "TRUSTLINE centre query refused: wrong centre")) >= 1
    assert other in text(anon, NUMBERS["controller"], f"CENTRE STATUS {other}")  # distribution.read may ask
    assert "not available for your role" in text(anon, NUMBERS["setter01"], "centre status")
    assert "not available for your role" in text(anon, NUMBERS["setter01"], "pending approvals")
    assert "Your questions" in text(anon, NUMBERS["setter01"], "status")


def test_unknown_and_shared_numbers_learn_nothing(anon, live, monkeypatch):
    reply = text(anon, STRANGER, "STATUS")
    assert reply == "This number is not registered with KAVACH TRUSTLINE."
    with SessionLocal() as db:
        ev = db.scalar(select(TrustlineEvent).where(TrustlineEvent.kind == "inbound")
                       .order_by(TrustlineEvent.id.desc()).limit(1))
        assert ev.outcome == "unknown_sender" and ev.user_id is None and STRANGER not in ev.from_masked
    monkeypatch.setattr(settings, "trustline_numbers", settings.trustline_numbers + f",auditor2={NUMBERS['auditor']}"
                        + f",admin={NUMBERS['auditor']}")
    assert "more than one KAVACH account" in text(anon, NUMBERS["auditor"], "STATUS")


def test_webhook_signatures_are_enforced(anon, client, auth, live):
    form = {"MessageSid": "SMFORGED0001", "From": f"whatsapp:{NUMBERS['controller']}", "Body": "STATUS"}
    assert signed(anon, "/webhook/inbound", form, good=False).status_code == 403
    assert anon.post(API + "/webhook/inbound", data=form).status_code == 403  # no signature at all
    # Signed for another URL (e.g. replayed against a different endpoint) is refused too.
    sig = twilio_signature(TOKEN, PUBLIC + API + "/webhook/status", form)
    assert anon.post(API + "/webhook/inbound", data=form, headers={"X-Twilio-Signature": sig}).status_code == 403
    tampered = dict(form, Body="MY TASKS")
    sig = twilio_signature(TOKEN, PUBLIC + API + "/webhook/inbound", form)
    assert anon.post(API + "/webhook/inbound", data=tampered, headers={"X-Twilio-Signature": sig}).status_code == 403
    s = client.get(f"{API}/status").json()
    assert s["webhook"]["rejected_24h"] >= 4
    assert any("TRUSTLINE webhook signature rejected" in n.body for n in messages_for("auditor", "incident"))


def test_duplicate_inbound_messages_are_answered_once(anon, live):
    first = text(anon, NUMBERS["controller"], "HELP", sid="SMDUPLICATE00000000000000000001")
    assert "commands" in first
    again = signed(anon, "/webhook/inbound", {"MessageSid": "SMDUPLICATE00000000000000000001",
                                               "From": f"whatsapp:{NUMBERS['controller']}", "Body": "HELP"})
    assert again.status_code == 200 and "<Message>" not in again.text
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(TrustlineEvent).where(
            TrustlineEvent.kind == "duplicate", TrustlineEvent.detail.like("%SMDUPLICATE%"))) == 1


def test_delivery_receipts_update_status_once_and_never_go_backwards(anon, client, live):
    note = messages_for("controller", "paper_generated")[-1]
    status = lambda s: signed(anon, "/webhook/status", {"MessageSid": note.provider_sid, "MessageStatus": s})  # noqa: E731
    assert status("delivered").status_code == 204
    assert status("delivered").status_code == 204  # duplicate receipt: ignored
    assert status("sent").status_code == 204  # late, out of order: ignored
    with SessionLocal() as db:
        n = db.get(Notification, note.id)
        assert n.status == "delivered" and n.delivered_at is not None
        assert db.scalar(select(func.count()).select_from(TrustlineEvent).where(
            TrustlineEvent.kind == "status", TrustlineEvent.ref.like(f"{note.provider_sid}:%"))) == 2
    assert status("read").status_code == 204
    with SessionLocal() as db:
        assert db.get(Notification, note.id).status == "read"
    assert client.get(f"{API}/status").json()["counts"]["delivered"] >= 1
    assert signed(anon, "/webhook/status", {"MessageSid": "SMUNKNOWN", "MessageStatus": "delivered"}).status_code == 204


def test_test_all_reaches_every_linked_number_once(client, auth, anon, live):
    assert client.post(f"{API}/test-all", json={}).status_code == 403  # controller
    assert client.post(f"{API}/test-all", headers=auth("trustee1"), json={}).status_code == 403
    assert anon.post(f"{API}/test-all", json={}).status_code == 401
    before = len(live.calls)
    r = client.post(f"{API}/test-all", headers=auth("admin"), json={})
    assert r.status_code == 201, r.text
    sent = r.json()
    assert len(sent) == len(set(NUMBERS.values())) and all(m["status"] == "queued" for m in sent)
    to = [c["To"] for c in live.calls[before:]]
    assert sorted(to) == sorted(f"whatsapp:{n}" for n in NUMBERS.values())  # each linked phone exactly once


def test_test_all_needs_linked_numbers(client, auth, monkeypatch):
    for name in ("trustline_numbers", "twilio_trustee_numbers", "twilio_controller_number"):
        monkeypatch.setattr(settings, name, "")
    r = client.post(f"{API}/test-all", headers=auth("admin"), json={})
    assert r.status_code == 409 and "TRUSTLINE_NUMBERS" in r.json()["detail"]


def test_failed_sends_are_retried_then_reported(client, auth, live):
    live.replies = [(503, {"message": "Service unavailable"})]
    r = client.post(f"{API}/test", headers=auth("admin"), json={})
    assert r.status_code == 201
    with SessionLocal() as db:
        n = db.get(Notification, r.json()["id"])
        assert n.status == "retrying" and n.attempts == 1 and n.next_attempt_at is not None
        n.next_attempt_at = tl.now()  # pretend the back-off has passed
        db.commit()
        assert tl.retry_due(db) == 1
        assert db.get(Notification, n.id).status == "sent"
    # A permanent error (e.g. the person never joined the sandbox) is not retried, and the admin hears of it.
    live.replies = [(400, {"message": "Recipient has not joined the sandbox"})]
    with SessionLocal() as db:
        setter = db.scalar(select(User).where(User.username == "setter01"))
        rows = tl.enqueue(db, event="question_approved", users=[setter], title="t", body="Approved: Q-TEST.")
        db.commit()  # delivery runs right after commit, in its own session
        db.expire_all()
        n = db.get(Notification, rows[0].id)
        assert n.status == "failed" and "not joined" in n.error and n.attempts == 1
    alert = messages_for("admin", "trustline.failure")[-1]
    assert alert.status == "in_app" and "could not be delivered" in alert.body
    # The admin can retry failed messages; a network error is retryable too.
    live.replies = [(201, {"sid": "SMRETRIED"})]
    assert client.post(f"{API}/retry", headers=auth("admin")).json()["count"] >= 1
    assert client.post(f"{API}/retry").status_code == 403  # controller


def test_provider_errors_never_block_core_actions(client, auth, live, monkeypatch):
    def down(*a, **k):
        raise httpx.ConnectError("network unreachable")

    monkeypatch.setattr(httpx, "post", down)
    q = new_question(client, auth, "setter01", "TRUSTLINE check: how many sides does a hexagon have in total?").json()
    r = client.post("/api/questions/review", headers=auth("setter01"), json={"ids": [q["id"]], "action": "submit"})
    assert r.status_code == 200 and r.json()["updated"][0]["status"] == "pending"
    note = messages_for("setter01", "question_submitted")[-1]
    assert note.status == "retrying" and "ConnectError" in note.error


def test_trustee_reminders(client, auth, live):
    exam_setup = client.get("/api/exams/setup").json()
    with SessionLocal() as db:
        centre = db.scalar(select(User.centre_id).where(User.username == "centre.online"))
    exam = client.post("/api/exams", json={"name": "TRUSTLINE Reminder Exam", "exam_date": future(),
                                           "duration_minutes": 120, "topic_order": [t["id"] for t in exam_setup["topics"]],
                                           "centre_ids": [centre]}).json()
    client.post(f"/api/exams/{exam['id']}/paper/generate")
    client.post(f"/api/exams/{exam['id']}/paper/finalise")
    rnd = client.post(f"/api/approvals/exams/{exam['id']}/submit").json()["current"]
    assert decide(client, auth, "trustee1", rnd["id"]).status_code == 200
    assert client.post(f"{API}/reminders", headers=auth("auditor")).status_code == 403
    r = client.post(f"{API}/reminders").json()
    assert r["count"] >= 4
    assert not [n for n in messages_for("trustee1", "reminder") if rnd["code"] in n.body]  # already decided
    reminder = [n for n in messages_for("trustee2", "reminder") if rnd["code"] in n.body][-1]
    assert reminder.status == "sent" and "/trustee" in reminder.body
    assert client.post(f"{API}/reminders").json()["count"] == 0  # at most once an hour
    # The automatic reminder waits for the configured age, then goes once per round.
    with SessionLocal() as db:
        assert tl.send_reminders(db, older_than_hours=12) == 0
        assert tl.send_reminders(db, older_than_hours=0) >= 4
        db.commit()
        assert tl.send_reminders(db, older_than_hours=0) == 0


def test_messages_never_carry_secrets_or_paper_content(live, flow):
    texts = [q.get("text", "") for q in flow["paper"].get("items", flow["paper"].get("questions", []))]
    assert texts
    with SessionLocal() as db:
        bodies = list(db.scalars(select(Notification.body)))
        stems = [t for t in db.scalars(select(Question.text).where(Question.text.in_(texts)))]
    assert bodies and stems
    for body in bodies:
        assert not re.search(r"\b[0-9a-f]{64}\b", body), body  # no full hashes, keys or tokens
        assert "BEGIN" not in body and "review_token" not in body and "token=" not in body
        assert not any(s in body for s in stems)
    for call in live.calls:
        assert not any(s in call["Body"] for s in stems)
