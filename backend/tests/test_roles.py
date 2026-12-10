"""Phase 4: sign-in, role permissions, question ownership and the setter -> controller workflow."""

import pytest

from tests.conftest import TEST_PASSWORD

ROLE_USERS = {
    "SUPER_ADMIN": "admin",
    "EXAM_CONTROLLER": "controller",
    "QUESTION_SETTER": "setter01",
    "TRUSTEE": "trustee1",
    "CENTRE_OPERATOR": "centre.offline",
    "AUDIT_OFFICER": "auditor",
}


def setter_id(client, auth, username="setter01"):
    return client.get("/api/auth/me", headers=auth(username)).json()["user"]["setter"]["id"]


def new_question(client, auth, username, text, status="draft", **extra):
    body = {"text": text, "options": ["Alpha", "Beta", "Gamma", "Delta"], "correct_index": 1,
            "difficulty": "easy", "topic_id": 3, "setter_id": setter_id(client, auth, username),
            "status": status, **extra}
    return client.post("/api/questions", json=body, headers=auth(username))


# ---------------- Sign-in ----------------

def test_six_roles_and_demo_accounts(client, auth):
    access = client.get("/api/admin/access", headers=auth("admin")).json()
    assert {r["code"] for r in access["roles"]} == set(ROLE_USERS)
    by_role = {r["code"]: r["users"] for r in access["roles"]}
    assert by_role["QUESTION_SETTER"] == 40 and by_role["TRUSTEE"] == 5
    assert all(n >= 1 for n in by_role.values())
    assert all("password" not in str(u).lower() for u in access["users"])  # no hashes leak


@pytest.mark.parametrize("role,username", ROLE_USERS.items())
def test_every_role_can_sign_in(anon, role, username):
    r = anon.post("/api/auth/login", json={"username": username, "password": TEST_PASSWORD})
    assert r.status_code == 200
    user = r.json()["user"]
    assert user["role"]["code"] == role and user["home"].startswith("/")
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert anon.get("/api/auth/me").json()["user"]["username"] == username


def test_wrong_password_and_unknown_user_look_the_same(anon):
    a = anon.post("/api/auth/login", json={"username": "controller", "password": "wrong-password"})
    b = anon.post("/api/auth/login", json={"username": "nobody-here", "password": "wrong-password"})
    assert a.status_code == b.status_code == 401
    assert a.json()["detail"].startswith("Incorrect username or password")
    assert b.json()["detail"].startswith("Incorrect username or password")


def test_lockout_after_repeated_failures(anon):
    for _ in range(5):
        anon.post("/api/auth/login", json={"username": "lockout-probe", "password": "nope-nope"})
    r = anon.post("/api/auth/login", json={"username": "lockout-probe", "password": "nope-nope"})
    assert r.status_code == 429


def test_logout_revokes_session(anon):
    r = anon.post("/api/auth/login", json={"username": "auditor", "password": TEST_PASSWORD})
    token = r.cookies["kavach_session"]
    headers = {"Authorization": f"Bearer {token}"}
    assert anon.get("/api/auth/me", headers=headers).status_code == 200
    assert anon.post("/api/auth/logout", headers=headers).status_code == 204
    assert anon.get("/api/auth/me", headers=headers).status_code == 401


def test_garbage_token_rejected(anon):
    assert anon.get("/api/auth/me", headers={"Authorization": "Bearer not-a-real-token"}).status_code == 401


def test_change_password_requires_current_password(anon):
    r = anon.post("/api/auth/login", json={"username": "trustee5", "password": TEST_PASSWORD})
    h = {"Authorization": f"Bearer {r.cookies['kavach_session']}"}
    bad = anon.post("/api/auth/change-password", headers=h,
                    json={"current_password": "wrong-one-123", "new_password": "another-pass-456"})
    assert bad.status_code == 400
    ok = anon.post("/api/auth/change-password", headers=h,
                   json={"current_password": TEST_PASSWORD, "new_password": "another-pass-456"})
    assert ok.status_code == 204
    assert anon.post("/api/auth/login", json={"username": "trustee5", "password": "another-pass-456"}).status_code == 200


# ---------------- Unauthorised access ----------------

PROTECTED_GETS = ["/api/questions", "/api/questions/stats", "/api/topics", "/api/setters", "/api/dashboard/summary",
                  "/api/system/overview", "/api/admin/access", "/api/audit/overview", "/api/setter/overview",
                  "/api/controller/readiness", "/api/trustee/overview", "/api/centre/overview"]


@pytest.mark.parametrize("path", PROTECTED_GETS)
def test_signed_out_requests_are_refused(anon, path):
    assert anon.get(path).status_code == 401


def test_health_stays_public(anon):
    assert anon.get("/api/health").status_code == 200


# role -> (allowed, forbidden) endpoints
MATRIX = {
    "admin": (["/api/admin/access", "/api/dashboard/summary", "/api/questions", "/api/audit/overview"],
              ["/api/setter/overview", "/api/trustee/overview", "/api/centre/overview"]),
    "controller": (["/api/questions", "/api/setters", "/api/controller/readiness", "/api/dashboard/summary"],
                   ["/api/admin/access", "/api/audit/overview", "/api/trustee/overview", "/api/centre/overview"]),
    "setter01": (["/api/setter/overview", "/api/questions", "/api/topics"],
                 ["/api/setters", "/api/dashboard/summary", "/api/admin/access", "/api/audit/overview",
                  "/api/controller/readiness", "/api/questions/ai-status", "/api/system/overview"]),
    "trustee1": (["/api/trustee/overview"],
                 ["/api/questions", "/api/topics", "/api/dashboard/summary", "/api/admin/access", "/api/setter/overview"]),
    "centre.online": (["/api/centre/overview"],
                      ["/api/questions", "/api/dashboard/summary", "/api/trustee/overview", "/api/audit/overview"]),
    "auditor": (["/api/audit/overview", "/api/dashboard/summary", "/api/system/overview"],
                ["/api/questions", "/api/admin/access", "/api/setters", "/api/controller/readiness"]),
}


@pytest.mark.parametrize("username", MATRIX)
def test_role_permission_matrix(client, auth, username):
    allowed, forbidden = MATRIX[username]
    for path in allowed:
        assert client.get(path, headers=auth(username)).status_code == 200, (username, path)
    for path in forbidden:
        assert client.get(path, headers=auth(username)).status_code == 403, (username, path)


@pytest.mark.parametrize("username", ["setter01", "trustee1", "centre.online", "auditor"])
def test_only_reviewers_can_approve_or_manage(client, auth, username):
    target = client.get("/api/questions", params={"status": "pending", "page_size": 1}).json()["items"][0]["id"]
    h = auth(username)
    r = client.post("/api/questions/review", json={"ids": [target], "action": "approve"}, headers=h)
    assert r.status_code == 403
    assert client.post("/api/questions/scan-duplicates", headers=h).status_code == 403
    assert client.post("/api/questions/generate", headers=h, json={
        "topic_id": 1, "setter_id": 1, "difficulty": "easy", "count": 10}).status_code == 403
    assert client.patch("/api/topics/1", json={"description": "x"}, headers=h).status_code == 403
    assert client.get("/api/questions/stats").json()["pending"] >= 1  # unchanged by refused requests


# ---------------- Question ownership ----------------

def test_setter_sees_only_own_questions(client, auth):
    me = setter_id(client, auth)
    page = client.get("/api/questions", params={"page_size": 100}, headers=auth("setter01")).json()
    assert page["total"] > 0 and all(q["setter"]["id"] == me for q in page["items"])
    # Asking for another setter's questions still returns only their own.
    forced = client.get("/api/questions", params={"setter_id": me + 1}, headers=auth("setter01")).json()
    assert all(q["setter"]["id"] == me for q in forced["items"])
    own_stats = client.get("/api/questions/stats", headers=auth("setter01")).json()
    assert own_stats["total"] == page["total"] < client.get("/api/questions/stats").json()["total"]


def test_setter_cannot_read_or_change_other_setters_questions(client, auth):
    me = setter_id(client, auth)
    other = client.get("/api/questions", params={"setter_id": me + 1, "status": "rejected", "page_size": 1}).json()["items"][0]
    h = auth("setter01")
    assert client.get(f"/api/questions/{other['id']}", headers=h).status_code == 404
    assert client.patch(f"/api/questions/{other['id']}", json={"explanation": "hijack"}, headers=h).status_code == 404
    assert client.delete(f"/api/questions/{other['id']}", headers=h).status_code == 404
    r = client.post("/api/questions/review", json={"ids": [other["id"]], "action": "submit"}, headers=h).json()
    assert r["updated"] == [] and r["skipped"][0]["reason"] == "not found"


def test_setter_cannot_create_for_someone_else_or_import(client, auth):
    me = setter_id(client, auth)
    body = {"text": "Which instrument measures atmospheric pressure in a weather station?",
            "options": ["Barometer", "Hygrometer", "Anemometer", "Thermometer"], "correct_index": 0,
            "difficulty": "easy", "topic_id": 5, "setter_id": me + 1}
    assert client.post("/api/questions", json=body, headers=auth("setter01")).status_code == 403
    assert client.post("/api/questions", json={**body, "setter_id": me, "source": "ocr"},
                       headers=auth("setter01")).status_code == 403
    assert client.post("/api/questions/bulk", json={"items": [body]}, headers=auth("setter01")).status_code == 403


def test_setter_workflow_draft_submit_reject_resubmit_approve(client, auth):
    h = auth("setter01")
    q = new_question(client, auth, "setter01", "Which shape has exactly three sides and three interior angles?").json()
    assert q["status"] == "draft" and q["source"] == "manual"

    # Edit own draft, then submit to the controller.
    assert client.patch(f"/api/questions/{q['id']}", json={"explanation": "A triangle."}, headers=h).status_code == 200
    r = client.post("/api/questions/review", json={"ids": [q["id"]], "action": "submit"}, headers=h).json()
    assert r["updated"][0]["status"] == "pending"

    # Under review: the setter can no longer edit or delete it, and cannot approve it.
    assert client.patch(f"/api/questions/{q['id']}", json={"explanation": "x"}, headers=h).status_code == 409
    assert client.delete(f"/api/questions/{q['id']}", headers=h).status_code == 409
    assert client.post("/api/questions/review", json={"ids": [q["id"]], "action": "approve"}, headers=h).status_code == 403

    # Controller rejects with a comment; the setter sees it on their dashboard.
    client.post("/api/questions/review", json={"ids": [q["id"]], "action": "reject", "note": "Options too similar"})
    overview = client.get("/api/setter/overview", headers=h).json()
    assert any(item["id"] == q["id"] and item["note"] == "Options too similar" for item in overview["rejections"])

    # The setter fixes it (rejected -> draft) and resubmits; the controller approves.
    edited = client.patch(f"/api/questions/{q['id']}", json={"options": ["Square", "Triangle", "Circle", "Pentagon"]},
                          headers=h).json()
    assert edited["status"] == "draft"
    client.post("/api/questions/review", json={"ids": [q["id"]], "action": "submit"}, headers=h)
    r = client.post("/api/questions/review", json={"ids": [q["id"]], "action": "approve"}).json()
    assert r["updated"][0]["status"] == "approved"

    # Approved questions are locked for the setter.
    assert client.patch(f"/api/questions/{q['id']}", json={"explanation": "y"}, headers=h).status_code == 409


def test_nobody_reviews_their_own_question(client, auth):
    """Even an account that holds review permission cannot approve a question it wrote."""
    from database import SessionLocal
    from models import Role, User

    q = new_question(client, auth, "setter02", "Which planet has the most prominent ring system in our solar system?",
                     status="pending").json()

    def set_role(code):
        with SessionLocal() as db:
            db.query(User).filter_by(username="setter02").one().role_id = db.query(Role).filter_by(code=code).one().id
            db.commit()

    set_role("EXAM_CONTROLLER")  # setter02 temporarily gains review rights
    try:
        r = client.post("/api/questions/review", json={"ids": [q["id"]], "action": "approve"},
                        headers=auth("setter02")).json()
        assert r["updated"] == [] and "you cannot review a question you wrote" in r["skipped"][0]["reason"]
    finally:
        set_role("QUESTION_SETTER")
    r = client.post("/api/questions/review", json={"ids": [q["id"]], "action": "approve"}).json()
    assert r["updated"][0]["status"] == "approved"  # a different reviewer may approve it


def test_setter_can_delete_own_draft(client, auth):
    q = new_question(client, auth, "setter01", "Which organ pumps blood through the human circulatory system?").json()
    assert client.delete(f"/api/questions/{q['id']}", headers=auth("setter01")).status_code == 204


# ---------------- Dashboards and audit ----------------

def test_setter_overview_progress(client, auth):
    o = client.get("/api/setter/overview", headers=auth("setter01")).json()
    assert o["quota"] == 75 and o["setter"]["code"] == "S-01"
    assert o["total"] == o["draft"] + o["pending"] + o["approved"] + o["rejected"]
    assert len(o["by_topic"]) == 10 and sum(t["count"] for t in o["by_topic"]) == o["total"]


def test_controller_readiness(client):
    r = client.get("/api/controller/readiness").json()
    assert len(r["topics"]) == 10 and r["paper_size"] == 90 and r["per_topic"] == 9 and r["max_per_setter"] == 6
    assert r["ready"] == (not r["issues"])
    assert r["eligible"] == client.get("/api/questions/stats").json()["eligible_for_paper"]


def test_role_dashboards(client, auth):
    t = client.get("/api/trustee/overview", headers=auth("trustee1")).json()
    assert t["required_approvals"] == 3 and len(t["trustees"]) == 5 and t["me"]["code"] == "T-1"
    c = client.get("/api/centre/overview", headers=auth("centre.offline")).json()
    assert c["mode"] == "offline"
    a = client.get("/api/audit/overview", headers=auth("auditor")).json()
    assert a["chain_intact"] and a["failed_logins_24h"] >= 1


def test_actions_are_audited_with_the_real_user(client, auth):
    events = client.get("/api/audit/overview", headers=auth("auditor")).json()
    actors = {e["actor"] for e in events["recent"]} | {e["actor"] for e in events["security"]}
    assert any(a.startswith("controller (Exam Controller)") for a in actors)
    assert any(a.startswith("setter01 (Question Setter)") for a in actors)
    assert not any("demo operator" in a for a in actors)
    assert client.get("/api/health").json()["audit_chain_intact"] is True
