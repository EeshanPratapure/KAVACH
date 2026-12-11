"""Phase 10: cross-cutting security checks, the Audit Logs API, the live Command Centre feed and the demo
workspace settings. Module-specific security tests live with each module (approvals, distribution, AIRLOCK,
forensics, roles)."""

import json
import re
from pathlib import Path

import pytest
from sqlalchemy import select

from config import Settings
from database import SessionLocal
from main import app
from models import AuditLog

# Endpoints that must work without signing in. Everything else must answer 401 to a signed-out caller.
# Logout without a session is a harmless no-op (204).
# Provider webhooks have no session by design; they must still refuse anything Twilio did not sign
# (503 in mock mode, 403 with a bad signature — see test_trustline.py and the test below).
WEBHOOKS = {("POST", "/api/trustline/webhook/inbound"), ("POST", "/api/trustline/webhook/status")}
PUBLIC = {("GET", "/api/health"), ("POST", "/api/auth/login"), ("POST", "/api/auth/logout"), ("GET", "/")} | WEBHOOKS


def _all_routes():
    out = []
    for path, ops in app.openapi()["paths"].items():
        for method in ops:
            out.append((method.upper(), path))
    return out


ROUTES = _all_routes()


def test_route_inventory_is_large_enough():
    # Guards against the sweep silently testing nothing.
    assert len(ROUTES) > 80


@pytest.mark.parametrize("method,path", [r for r in ROUTES if r not in PUBLIC])
def test_every_api_route_refuses_signed_out_callers(anon, method, path):
    url = re.sub(r"\{[^}]+\}", "1", path)
    r = anon.request(method, url, json={} if method in ("POST", "PUT", "PATCH") else None)
    assert r.status_code == 401, (method, path, r.status_code)


@pytest.mark.parametrize("method,path", sorted(WEBHOOKS))
def test_webhooks_refuse_unsigned_callers(anon, method, path):
    r = anon.request(method, path, data={"MessageSid": "SMx", "From": "whatsapp:+10000000000", "Body": "STATUS"})
    assert r.status_code in (403, 503), r.status_code


def test_responses_never_contain_private_key_material(client, auth):
    """Public keys may be published; private keys, data keys and secrets must never appear in an API response."""
    paths = ["/api/approvals/public-keys", "/api/distribution/public-key", "/api/system/overview",
             "/api/dashboard/summary", "/api/dashboard/live", "/api/auth/me", "/api/questions/ai-status",
             "/api/notifications/status"]
    for p in paths:
        r = client.get(p)
        assert r.status_code == 200, p
        body = r.text
        for marker in ("PRIVATE KEY", "private_key", "data_key", "password_hash", "auth_token", "api_key\":\""):
            assert marker not in body, (p, marker)
    me = client.get("/api/auth/me", headers=auth("auditor")).json()
    assert "password" not in json.dumps(me).lower().replace("change-password", "")


# ---------------- Audit Logs API ----------------

@pytest.mark.parametrize("username,status", [("admin", 200), ("auditor", 200), ("controller", 403),
                                             ("setter01", 403), ("trustee1", 403), ("centre.online", 403)])
def test_audit_log_is_readable_only_by_admin_and_auditor(client, auth, username, status):
    assert client.get("/api/audit/events", headers=auth(username)).status_code == status
    assert client.get("/api/audit/verify", headers=auth(username)).status_code == status


def test_audit_log_filters_and_pages(client, auth):
    h = auth("auditor")
    first = client.get("/api/audit/events", params={"limit": 5}, headers=h).json()
    assert len(first["items"]) == 5 and first["has_more"] and first["total"] >= 5
    ids = [e["id"] for e in first["items"]]
    assert ids == sorted(ids, reverse=True)
    nxt = client.get("/api/audit/events", params={"limit": 5, "before_id": ids[-1]}, headers=h).json()
    assert all(e["id"] < ids[-1] for e in nxt["items"])
    security = client.get("/api/audit/events", params={"category": "security"}, headers=h).json()
    assert security["items"] and all(e["category"] == "security" for e in security["items"])
    found = client.get("/api/audit/events", params={"q": "Sign-in"}, headers=h).json()
    assert all("sign-in" in (e["action"] + e["actor"] + e["target"]).lower() for e in found["items"])
    assert client.get("/api/audit/events", params={"severity": "bogus"}, headers=h).status_code == 422
    assert client.get("/api/audit/events", params={"limit": 1000}, headers=h).status_code == 422


def test_investigation_details_are_hidden_from_the_super_admin(client, auth):
    case = client.post("/api/forensics/investigations", headers=auth("auditor"),
                       json={"title": "Sweep test case title"})
    assert case.status_code == 201, case.text
    admin = client.get("/api/audit/events", params={"category": "forensics"}, headers=auth("admin")).json()
    auditor = client.get("/api/audit/events", params={"category": "forensics"}, headers=auth("auditor")).json()
    assert admin["items"] and all(e["details_hidden"] and e["details"] == {} for e in admin["items"])
    assert "Sweep test case title" not in json.dumps(admin)
    assert any("Sweep test case title" in json.dumps(e["details"]) for e in auditor["items"])


def test_tampering_with_a_stored_entry_breaks_the_chain(client, auth):
    h = auth("auditor")
    assert client.get("/api/audit/verify", headers=h).json()["intact"]
    with SessionLocal() as db:
        entry = db.scalars(select(AuditLog).order_by(AuditLog.id).limit(1).offset(2)).one()
        original = entry.action
        entry.action = original + " (edited)"
        db.commit()
        broken_id = entry.id
    try:
        report = client.get("/api/audit/verify", headers=h).json()
        assert report["intact"] is False and report["broken_at_id"] == broken_id
        assert client.get("/api/dashboard/live").json()["chain_intact"] is False
    finally:
        with SessionLocal() as db:
            db.get(AuditLog, broken_id).action = original
            db.commit()
    assert client.get("/api/audit/verify", headers=h).json()["intact"]


# ---------------- Command Centre live feed ----------------

def test_live_feed_is_for_dashboard_roles_and_hides_sign_ins_and_cases(client, auth):
    for user, status in [("controller", 200), ("admin", 200), ("auditor", 200), ("setter01", 403),
                         ("trustee1", 403), ("centre.online", 403)]:
        assert client.get("/api/dashboard/live", headers=auth(user)).status_code == status, user
    live = client.get("/api/dashboard/live").json()
    assert live["activity"] and all(e["category"] not in ("security", "forensics") for e in live["activity"])
    assert live["offline_centres"] == 100 and 0 <= live["vaults_registered"] <= 100
    assert live["failed_logins_24h"] >= 0 and live["chain_checked"] > 0


def test_summary_counts_seeded_sample_questions(client):
    q = client.get("/api/dashboard/summary").json()["questions"]
    assert 0 < q["sample_approved"] <= q["approved"]


def test_seed_does_not_claim_reviews_or_checks_that_never_happened():
    with SessionLocal() as db:
        actions = set(db.scalars(select(AuditLog.action).where(AuditLog.actor == "seed script")))
        assert "Synthetic sample questions loaded" in actions
        fabricated = db.scalars(select(AuditLog.action).where(
            AuditLog.action.in_(["Review batch completed", "Audit chain verified", "Question bank imported"]))).all()
        assert fabricated == []


# ---------------- Demo workspace (DATA_DIR) ----------------

def test_data_dir_moves_every_data_path(tmp_path, monkeypatch):
    for name in ("DATABASE_URL", "DNA_KEY_FILE", "TRUSTEE_KEY_DIR", "PACKAGE_DIR", "PACKAGE_KEY_FILE",
                 "DISTRIBUTION_KEY_FILE", "EVIDENCE_DIR", "EVIDENCE_KEY_FILE"):
        monkeypatch.delenv(name, raising=False)
    s = Settings(_env_file=None, data_dir=str(tmp_path))
    root = tmp_path.resolve()
    paths = [s.database_url.removeprefix("sqlite:///"), s.dna_key_file, s.trustee_key_dir, s.package_dir,
             s.package_key_file, s.distribution_key_file, s.evidence_dir, s.evidence_key_file, s.keys_dir]
    for p in paths:
        assert Path(p).resolve().is_relative_to(root), p
    # An explicit setting still wins.
    explicit = Settings(_env_file=None, data_dir=str(tmp_path), package_dir=str(tmp_path / "elsewhere"))
    assert explicit.package_dir == str(tmp_path / "elsewhere")


def test_without_data_dir_paths_stay_in_backend(monkeypatch):
    for name in ("DATABASE_URL", "PACKAGE_DIR", "DATA_DIR"):
        monkeypatch.delenv(name, raising=False)
    s = Settings(_env_file=None)
    backend = Path(__file__).resolve().parent.parent
    assert Path(s.package_dir) == backend / "packages"
    assert s.keys_dir == backend / "keys"
