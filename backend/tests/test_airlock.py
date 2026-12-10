"""Phase 8: KAVACH AIRLOCK — pre-authorised, dual-custody offline release.

The vault side runs in tests/airlock_vault.py with no network access: everything it checks comes from
the trust bundle pinned at registration, the capsule, the package file and the custodians' passphrases.
Tests run in order and share one exam (module-scoped), like a real exam day.
"""

import json
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi.testclient import TestClient
from sqlalchemy import select

from database import SessionLocal
from main import app
from models import AirlockEvent, AuditLog, AuthorizationCapsule, Centre, CentrePackage, User, VaultDevice
from sample_data import accounts
from services import airlock as svc
from services import distribution as dist
from tests.airlock_vault import Refused, Vault, utc
from tests.test_trustee_approval import decide, future
from utils.hashing import sha256_hex

EXAMS = "/api/exams"
AIR = "/api/airlock"
PASS_A, PASS_B = "custodian-a passphrase", "custodian-b passphrase"


def _login(username: str, password: str) -> dict:
    r = TestClient(app).post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.cookies['kavach_session']}"}


def _centre(username: str) -> Centre:
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.username == username))
        return db.get(Centre, u.centre_id)


@pytest.fixture(scope="module")
def people(auth):
    """Two custodians for centre.offline's centre and two for a second offline centre."""
    first = _centre("centre.offline")
    with SessionLocal() as db:
        other = db.scalar(select(Centre).where(Centre.mode == "offline", Centre.id != first.id)
                          .order_by(Centre.code.desc()).limit(1))
        ops = accounts.create_centre_operators(db, [other.id])
        seconds = accounts.create_second_custodians(db, [first.id, other.id])
        db.commit()
        other_id, other_code = other.id, other.code
    creds = {u: p for u, _c, p in ops + seconds}
    a2 = next(u for u in creds if u.startswith("op."))
    b1 = next(u for u in creds if u.startswith("op2.") and first.code.lower() in u)
    b2 = next(u for u in creds if u.startswith("op2.") and other_code.lower() in u)
    return {
        "c1": {"id": first.id, "code": first.code, "A": auth("centre.offline"), "B": _login(b1, creds[b1]),
               "a_user": "centre.offline", "b_user": b1},
        "c2": {"id": other_id, "code": other_code, "A": _login(a2, creds[a2]), "B": _login(b2, creds[b2]),
               "a_user": a2, "b_user": b2},
    }


@pytest.fixture(scope="module")
def flow(client, auth, people):
    setup = client.get(f"{EXAMS}/setup").json()
    online = next(c["id"] for c in setup["centres"] if c["mode"] == "online")
    centres = [online, people["c1"]["id"], people["c2"]["id"]]
    r = client.post(EXAMS, json={"name": "AIRLOCK Flow Exam", "exam_date": future(30), "duration_minutes": 180,
                                 "topic_order": [t["id"] for t in setup["topics"]], "centre_ids": centres})
    assert r.status_code == 201, r.text
    exam = r.json()
    assert client.post(f"{EXAMS}/{exam['id']}/paper/generate").status_code == 200
    assert client.post(f"{EXAMS}/{exam['id']}/paper/finalise").status_code == 200
    sub = client.post(f"/api/approvals/exams/{exam['id']}/submit")
    assert sub.status_code == 200, sub.text
    return {"exam": exam, "round_id": sub.json()["current"]["id"], "start": utc(exam["exam_date"]), "vaults": {}}


def state(h) -> dict:
    r = TestClient(app).get(f"{AIR}/centre/state", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def setup_vault(people, flow, key: str) -> Vault:
    """Register the vault and enrol both custodians, each signed in separately."""
    p = people[key]
    v = Vault(p["code"], p["id"])
    v.pin(state(p["A"])["trust"])
    c = TestClient(app)
    assert c.post(f"{AIR}/centre/device", headers=p["A"], json={"public_key": v.device_pub}).status_code == 200
    for slot, user, pw in (("A", p["a_user"], PASS_A), ("B", p["b_user"], PASS_B)):
        pub = v.enrol(slot, user, pw)
        r = c.post(f"{AIR}/centre/custodians", headers=p[slot], json={"public_key": pub, "device_key_id": v.device_id})
        assert r.status_code == 200, r.text
        assert r.json()["slot"] == slot
    v.pin(state(p["A"])["trust"])  # trustee keys exist once trustees have signed
    flow["vaults"][key] = v
    return v


def overview(client, flow) -> dict:
    r = client.get(f"{AIR}/overview", params={"exam_id": flow["exam"]["id"]})
    assert r.status_code == 200, r.text
    return r.json()


def package_bytes(h, pkg_id: int) -> bytes:
    r = TestClient(app).get(f"{AIR}/centre/packages/{pkg_id}/file", headers=h)
    assert r.status_code == 200, r.text
    return r.content


def resign(doc: dict, manifest: dict) -> dict:
    """Simulate a capsule produced by a compromised or faulty issuer that still holds the signing key."""
    with SessionLocal() as db:
        text, sig = svc.sign_doc(db, manifest)
    return {**doc, "manifest_json": text, "signature": sig}


# ---------------- access ----------------

def test_only_offline_centre_operators_use_the_vault_api(client, auth, anon, people):
    assert anon.get(f"{AIR}/centre/state").status_code == 401
    assert client.get(f"{AIR}/centre/state").status_code == 403  # controller
    assert client.get(f"{AIR}/centre/state", headers=auth("trustee1")).status_code == 403
    r = client.get(f"{AIR}/centre/state", headers=auth("centre.online"))
    assert r.status_code == 409 and "offline centres" in r.json()["detail"]
    assert client.get(f"{AIR}/overview", headers=people["c1"]["A"]).status_code == 403
    assert anon.get(f"{AIR}/overview").status_code == 401


def test_custodians_need_a_registered_vault_and_two_people(people, flow):
    p, c = people["c1"], TestClient(app)
    early = Vault(p["code"], p["id"])
    r = c.post(f"{AIR}/centre/custodians", headers=p["A"],
               json={"public_key": early.enrol("A", "x", "pw"), "device_key_id": early.device_id})
    assert r.status_code == 409 and "Register" in r.json()["detail"]
    v = setup_vault(people, flow, "c1")
    s = state(p["A"])
    assert s["device"]["key_id"] == v.device_id and s["my_slot"] == "A"
    assert [(k["slot"], k["username"]) for k in s["custodians"]] == [("A", p["a_user"]), ("B", p["b_user"])]
    assert state(p["B"])["my_slot"] == "B"


def test_no_capsule_without_three_of_five_approvals(client, auth, people, flow):
    dist_r = client.post(f"/api/distribution/exams/{flow['exam']['id']}/packages", json={})
    assert dist_r.status_code == 409
    for t in ("trustee1", "trustee2"):
        assert decide(client, auth, t, flow["round_id"]).status_code == 200
    r = client.post(f"{AIR}/exams/{flow['exam']['id']}/capsules", json={})
    assert r.status_code == 409
    assert decide(client, auth, "trustee3", flow["round_id"]).status_code == 200
    assert client.post(f"/api/distribution/exams/{flow['exam']['id']}/packages", json={}).status_code == 200


def test_only_the_controller_issues_capsules(client, auth, people, flow):
    url = f"{AIR}/exams/{flow['exam']['id']}/capsules"
    for h in (people["c1"]["A"], auth("admin"), auth("auditor"), auth("trustee1")):
        assert client.post(url, json={}, headers=h).status_code == 403


def test_capsule_is_issued_only_to_ready_centres_and_binds_everything(client, people, flow):
    r = client.post(f"{AIR}/exams/{flow['exam']['id']}/capsules", json={})
    assert r.status_code == 200, r.text
    body = r.json()
    assert [c["exam_code"] for c in body["issued"]] == [flow["exam"]["code"]]
    assert {s["centre_code"]: s["reason"] for s in body["skipped"]} == {people["c2"]["code"]: "AIRLOCK vault not registered"}
    again = client.post(f"{AIR}/exams/{flow['exam']['id']}/capsules", json={}).json()
    assert again["issued"] == [] and len(again["skipped"]) == 2

    doc = TestClient(app).get(f"{AIR}/centre/capsule", headers=people["c1"]["A"]).json()
    m = json.loads(doc["manifest_json"])
    with SessionLocal() as db:
        pkg = db.get(CentrePackage, m["package"]["id"])
        cap = db.get(AuthorizationCapsule, doc["capsule_id"])
        rnd_id, dek = pkg.round_id, svc.data_key(db, pkg)
        assert pkg.centre_id == people["c1"]["id"] and cap.round_id == rnd_id
    assert m["exam"]["id"] == flow["exam"]["id"] and m["centre"]["code"] == people["c1"]["code"]
    assert m["package"]["ciphertext_sha256"] == pkg.ciphertext_sha256 and m["approval"]["round_id"] == rnd_id
    assert m["policy"]["max_releases"] == 1 and m["policy"]["dual_custody"] is True
    assert utc(m["policy"]["not_before"]) < flow["start"] < utc(m["policy"]["not_after"])
    ev = m["approval"]["evidence"]
    assert sorted(e["trustee"] for e in ev) == ["T-1", "T-2", "T-3"]
    assert {json.loads(e["payload"])["package_sha256"] for e in ev} == {m["approval"]["package_sha256"]}
    assert {json.loads(e["payload"])["round"] for e in ev} == {m["approval"]["round"]}
    # The data key is nowhere in the capsule, and neither share alone is the key.
    text = doc["manifest_json"]
    assert dek.hex() not in text
    shares = [bytes.fromhex(c["wrapped_share"]) for c in m["custody"]["custodians"]]
    assert all(dek not in s for s in shares)
    # Private keys, passphrases and answer keys are never part of it either.
    assert "correct_index" not in text and "private" not in text.lower()


def test_valid_package_and_capsule_verify_without_internet(people, flow):
    v, p = flow["vaults"]["c1"], people["c1"]
    s = state(p["A"])
    v.pin(s["trust"])  # refresh while online: trustee keys now exist (signed list)
    doc, pkg = s["capsule"], package_bytes(p["A"], s["package"]["id"])
    flow["doc1"], flow["pkg1"] = doc, pkg
    # From here on the vault uses only what it already holds (no client calls).
    receipt = v.provision(pkg, doc, datetime.now(timezone.utc))
    receipt_body = json.loads(receipt["body"])
    assert receipt_body["kind"] == "provisioned" and receipt_body["data"]["ciphertext_sha256"] == sha256_hex(pkg)


def test_three_of_five_is_checked_offline(people, flow):
    v, doc, now = flow["vaults"]["c1"], flow["doc1"], datetime.now(timezone.utc)
    m = json.loads(doc["manifest_json"])
    two = {**m, "approval": {**m["approval"], "evidence": m["approval"]["evidence"][:2]}}
    dup = {**m, "approval": {**m["approval"], "evidence": m["approval"]["evidence"][:2] + [m["approval"]["evidence"][0]]}}
    bad = json.loads(json.dumps(m))
    bad["approval"]["evidence"][2]["signature"] = "00" * 64
    other_round = json.loads(json.dumps(m))
    other_round["approval"]["package_sha256"] = "ab" * 32  # evidence was for a different paper version
    for forged in (two, dup, bad, other_round):
        with pytest.raises(Refused, match="valid trustee approvals"):
            v.check_capsule(*_doc(resign(doc, forged)), now)


def _doc(d: dict) -> tuple[str, str]:
    return d["manifest_json"], d["signature"]


def test_invalid_signature_and_modified_capsule_are_rejected(people, flow):
    v, doc, now = flow["vaults"]["c1"], flow["doc1"], datetime.now(timezone.utc)
    with pytest.raises(Refused, match="signature"):
        v.check_capsule(doc["manifest_json"], "11" * 64, now)
    longer = doc["manifest_json"].replace(json.loads(doc["manifest_json"])["policy"]["not_after"], "2099-01-01T00:00:00+00:00")
    with pytest.raises(Refused, match="signature"):
        v.check_capsule(longer, doc["signature"], now)


def test_modified_package_is_rejected(flow):
    v, doc, pkg = flow["vaults"]["c1"], flow["doc1"], bytearray(flow["pkg1"])
    pkg[40] ^= 0x01
    n = len(v.events)
    with pytest.raises(Refused, match="hash"):
        v.provision(bytes(pkg), doc, datetime.now(timezone.utc))
    assert json.loads(v.events[n]["body"])["kind"] == "provisioning_rejected"


def test_wrong_centre_capsule_and_package_are_rejected(client, people, flow):
    v2 = setup_vault(people, flow, "c2")
    r = client.post(f"{AIR}/exams/{flow['exam']['id']}/capsules", json={"centre_ids": [people["c2"]["id"]]})
    assert len(r.json()["issued"]) == 1
    s2 = state(people["c2"]["A"])
    pkg2 = package_bytes(people["c2"]["A"], s2["package"]["id"])
    now = datetime.now(timezone.utc)
    with pytest.raises(Refused, match="another centre"):
        v2.provision(pkg2, flow["doc1"], now)  # centre 1's capsule in centre 2's vault
    with pytest.raises(Refused, match="hash|size"):
        v2.provision(flow["pkg1"], s2["capsule"], now)  # centre 1's package with centre 2's capsule
    # Asking the server for another centre's package is refused and logged.
    r = TestClient(app).get(f"{AIR}/centre/packages/{state(people['c1']['A'])['package']['id']}/file",
                            headers=people["c2"]["A"])
    assert r.status_code == 404
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.action == "AIRLOCK access refused: wrong centre"))
    v2.provision(pkg2, s2["capsule"], now)
    flow["doc2"] = s2["capsule"]


def test_release_policy_window_and_clock(flow):
    v, start = flow["vaults"]["c1"], flow["start"]
    with pytest.raises(Refused, match="not open yet"):
        v.confirm("A", PASS_A, start - timedelta(hours=3))
    with pytest.raises(Refused, match="expired"):
        v.confirm("A", PASS_A, start + timedelta(days=1))
    with pytest.raises(Refused, match="behind"):  # a clock wound back before the last signed time
        v.confirm("A", PASS_A, v.time_floor - timedelta(minutes=5))


def test_single_custodian_cannot_release(flow):
    v, at = flow["vaults"]["c1"], flow["start"] + timedelta(minutes=1)
    with pytest.raises(Refused, match="wrong passphrase"):
        v.confirm("A", PASS_B, at)
    v.confirm("A", PASS_A, at)
    with pytest.raises(Refused, match="already confirmed"):
        v.confirm("A", PASS_A, at)
    with pytest.raises(Refused, match="both custodians"):
        v.release_paper(at)
    # Custodian A's share alone does not open the package.
    m = v.capsule
    with pytest.raises(Exception):
        AESGCM(v.confirmed["A"]).decrypt(v.package[6:18], v.package[18:], m["package"]["binding"].encode())


def test_two_custodians_release_the_paper(flow):
    v, at = flow["vaults"]["c1"], flow["start"] + timedelta(minutes=2)
    v.confirm("B", PASS_B, at)
    paper = v.release_paper(at)
    assert paper["centre"]["code"] == v.centre_code and len([q for s in paper["sections"] for q in s["questions"]]) == 90
    q = paper["sections"][0]["questions"][0]
    assert set(q) == {"number", "text", "options"}


def test_repeated_release_is_prevented(flow):
    v, at = flow["vaults"]["c1"], flow["start"] + timedelta(minutes=3)
    with pytest.raises(Refused, match="already released"):
        v.confirm("A", PASS_A, at)
    with pytest.raises(Refused, match="already released"):
        v.release_paper(at)


def test_audit_syncs_once_after_reconnection(client, people, flow):
    v, p, c = flow["vaults"]["c1"], people["c1"], TestClient(app)
    events = v.pending()
    r = c.post(f"{AIR}/centre/sync", headers=p["B"], json={"device_key_id": v.device_id, "events": events})
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["accepted"]) == len(events) and body["rejected"] == [] and body["server_seq"] == len(v.events)
    v.synced_seq = body["server_seq"]
    again = c.post(f"{AIR}/centre/sync", headers=p["A"], json={"device_key_id": v.device_id, "events": events}).json()
    assert again["accepted"] == [] and len(again["duplicates"]) == len(events)
    with SessionLocal() as db:
        rows = list(db.scalars(select(AirlockEvent).where(AirlockEvent.centre_id == p["id"])))
        assert len(rows) == len(events) and len({r.event_id for r in rows}) == len(rows)
        cap = db.get(AuthorizationCapsule, flow["doc1"]["capsule_id"])
        assert cap.provisioned_at and cap.released_at and p["a_user"] in cap.released_by and p["b_user"] in cap.released_by
        assert cap.release_flag == ""
        pkg = db.get(CentrePackage, cap.package_id)
        assert pkg.status == "transferred" and pkg.transfer_medium == "airlock-download"
        actions = set(db.scalars(select(AuditLog.action)))
    assert {"AIRLOCK provisioning receipt", "AIRLOCK custodian confirmed",
            "AIRLOCK paper released under dual custody", "AIRLOCK audit synchronised"} <= actions
    ov = overview(client, flow)
    row = next(r for r in ov["centres"] if r["centre_id"] == p["id"])
    assert row["readiness"] == "released" and row["synced_events"] == len(events)


def test_tampered_or_out_of_order_events_are_rejected(people, flow):
    v, p, c = flow["vaults"]["c1"], people["c1"], TestClient(app)
    first = v.log("note", {"n": 1}, datetime.now(timezone.utc))
    second = v.log("note", {"n": 2}, datetime.now(timezone.utc))
    r = c.post(f"{AIR}/centre/sync", headers=p["A"], json={"device_key_id": v.device_id,
                                                         "events": [{"body": second["body"], "signature": second["signature"]}]}).json()
    assert r["accepted"] == [] and "Out of order" in r["rejected"][0]["reason"]
    forged = first["body"].replace('"n":1', '"n":9')
    r = c.post(f"{AIR}/centre/sync", headers=p["A"], json={"device_key_id": v.device_id,
                                                         "events": [{"body": forged, "signature": first["signature"]}]}).json()
    assert "signature" in r["rejected"][0]["reason"]
    # Another centre's operator cannot push events into this vault's log.
    r = c.post(f"{AIR}/centre/sync", headers=people["c2"]["A"], json={"device_key_id": v.device_id, "events": []})
    assert r.status_code == 404
    r = c.post(f"{AIR}/centre/sync", headers=p["A"], json={"device_key_id": v.device_id, "events": v.pending()}).json()
    assert len(r["accepted"]) == 2


def test_revocation_reaches_the_vault_only_when_it_reconnects(client, people, flow):
    v2, p = flow["vaults"]["c2"], people["c2"]
    cap_id = flow["doc2"]["capsule_id"]
    assert client.post(f"{AIR}/capsules/{cap_id}/revoke", json={"reason": "Suspected compromise"},
                       headers=p["A"]).status_code == 403
    r = client.post(f"{AIR}/capsules/{cap_id}/revoke", json={"reason": "Suspected compromise"})
    assert r.status_code == 200 and r.json()["status"] == "revoked"
    at = flow["start"] + timedelta(minutes=1)
    # Still disconnected: the vault has not heard of it yet (documented limit), so A can confirm.
    v2.confirm("A", PASS_A, at)
    # A forged notice is ignored; the signed one arrives at the next sync and blocks the release.
    assert v2.apply_revocations([{"notice_json": '{"capsule":"%s","centre":"%s"}' % (v2.capsule["capsule"], v2.centre_code),
                                  "signature": "00" * 64}], at) == 0
    sync = TestClient(app).post(f"{AIR}/centre/sync", headers=p["A"],
                                json={"device_key_id": v2.device_id, "events": v2.pending()}).json()
    v2.synced_seq = sync["server_seq"]
    v2.accept_time(sync["time"])
    assert v2.apply_revocations(sync["revocations"], at) == 1
    with pytest.raises(Refused, match="revoked"):
        v2.confirm("B", PASS_B, at)
    with pytest.raises(Refused, match="revoked"):
        v2.release_paper(at)
    # Issuing again creates a new capsule (not the revoked one), and custodians can't change meanwhile.
    new = client.post(f"{AIR}/exams/{flow['exam']['id']}/capsules", json={"centre_ids": [p["id"]]}).json()
    assert new["issued"][0]["code"] != v2.capsule["capsule"]
    r = TestClient(app).post(f"{AIR}/centre/custodians", headers=p["A"],
                             json={"public_key": v2.enrol("A", p["a_user"], PASS_A), "device_key_id": v2.device_id})
    assert r.status_code == 409


def test_exported_capsule_file_is_signed_and_keyless(client, people, flow):
    cap = next(r["capsule"] for r in overview(client, flow)["centres"] if r["centre_id"] == people["c2"]["id"])
    r = client.get(f"{AIR}/capsules/{cap['id']}/file")
    assert r.status_code == 200 and r.headers["content-disposition"].endswith('.kvtac"')
    f = r.json()
    assert f["format"] == "KAVACH-TAC-FILE" and len(f["revocations"]) == 1
    with SessionLocal() as db:
        pub = dist.public_key_hex(db)
        pkg = db.get(CentrePackage, json.loads(f["manifest_json"])["package"]["id"])
        dek = svc.data_key(db, pkg)
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(pub)).verify(bytes.fromhex(f["signature"]), f["manifest_json"].encode())
    assert dek.hex() not in r.text


def test_reissuing_a_package_revokes_its_capsule(client, people, flow):
    row = next(r for r in overview(client, flow)["centres"] if r["centre_id"] == people["c2"]["id"])
    r = client.post(f"/api/distribution/packages/{row['package_id']}/retry", json={"reason": "USB drive lost"})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        cap = db.get(AuthorizationCapsule, row["capsule"]["id"])
        assert cap.status == "revoked" and "reissued" in cap.revoke_reason


def test_release_outside_the_window_is_flagged_on_sync(client, people, flow):
    """A vault whose clock was wrong still has to report it: the server flags the release."""
    with SessionLocal() as db:
        cap = db.get(AuthorizationCapsule, flow["doc1"]["capsule_id"])
        dev = db.scalar(select(VaultDevice).where(VaultDevice.key_id == flow["vaults"]["c1"].device_id))
        effect = svc.apply_effect(db, dev, {"kind": "released", "at": "2001-01-01T00:00:00+00:00",
                                            "data": {"capsule": cap.code}}, "x")
        assert effect[2] == "critical" and cap.release_flag
        db.rollback()
