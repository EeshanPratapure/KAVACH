"""Phase 7: centre portal and secure online distribution.

Covers the approval gate, AES-256-GCM sealing, Ed25519 manifest signatures, centre isolation,
unauthorised roles, resumable (Range) downloads, verification (hash mismatch, invalid signature,
substituted / wrong-centre packages), retries, offline transfers and audit records.

Tests run in order and share one distribution flow (module-scoped), like a real exam day.
"""

import json
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi.testclient import TestClient
from sqlalchemy import select

from config import settings
from database import SessionLocal
from main import app
from models import AuditLog, Centre, CentrePackage, PackageEvent, User
from sample_data import accounts
from services import distribution as svc
from tests.test_trustee_approval import decide, future
from utils.hashing import sha256_hex

EXAMS = "/api/exams"
DIST = "/api/distribution"
MINE = "/api/centre/packages"


def _centre_of(username: str) -> int:
    with SessionLocal() as db:
        return db.scalar(select(User.centre_id).where(User.username == username))


@pytest.fixture(scope="module")
def second_operator():
    """A freshly created operator account for a second online centre: (username, headers, centre_id)."""
    taken = _centre_of("centre.online")
    with SessionLocal() as db:
        cid = db.scalar(select(Centre.id).where(Centre.mode == "online", Centre.id != taken)
                        .order_by(Centre.code.desc()).limit(1))
        rows = accounts.create_centre_operators(db, [cid])
        db.commit()
    assert len(rows) == 1
    username, _code, password = rows[0]
    r = TestClient(app).post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return username, {"Authorization": f"Bearer {r.cookies['kavach_session']}"}, cid


@pytest.fixture(scope="module")
def flow(client, auth, second_operator):
    """An exam at three centres (two online, one offline), submitted for approval."""
    setup = client.get(f"{EXAMS}/setup").json()
    centres = [_centre_of("centre.online"), second_operator[2], _centre_of("centre.offline")]
    r = client.post(EXAMS, json={"name": "Distribution Flow Exam", "exam_date": future(), "duration_minutes": 180,
                                 "topic_order": [t["id"] for t in setup["topics"]], "centre_ids": centres})
    assert r.status_code == 201, r.text
    exam = r.json()
    assert client.post(f"{EXAMS}/{exam['id']}/paper/generate").status_code == 200
    assert client.post(f"{EXAMS}/{exam['id']}/paper/finalise").status_code == 200
    sub = client.post(f"/api/approvals/exams/{exam['id']}/submit")
    assert sub.status_code == 200, sub.text
    return {"exam": exam, "round_id": sub.json()["current"]["id"], "online": centres[0],
            "online2": centres[1], "offline": centres[2]}


def overview(client, flow) -> dict:
    r = client.get(f"{DIST}/exams/{flow['exam']['id']}")
    assert r.status_code == 200, r.text
    return r.json()


def pkg_for(client, flow, centre_id: int) -> dict:
    row = next(c for c in overview(client, flow)["centres"] if c["id"] == centre_id)
    return row["package"]


def download(client, headers, pkg_id: int) -> bytes:
    r = client.get(f"{MINE}/{pkg_id}/file", headers=headers)
    assert r.status_code == 200, r.text
    return r.content


def verify(client, headers, pkg_id: int, blob: bytes, client_signature: str = "valid"):
    return client.post(f"{MINE}/{pkg_id}/verify", headers=headers,
                       json={"ciphertext_sha256": sha256_hex(blob), "size": len(blob),
                             "client_signature": client_signature})


# ---------- approval gate ----------

def test_unapproved_paper_cannot_be_distributed(client, flow):
    r = client.post(f"{DIST}/exams/{flow['exam']['id']}/packages", json={})
    assert r.status_code == 409 and "3 valid, signed trustee approvals" in r.json()["detail"]
    assert overview(client, flow)["eligible"] is False


def test_two_approvals_still_block_distribution(client, auth, flow):
    for t in ("trustee1", "trustee2"):
        assert decide(client, auth, t, flow["round_id"]).status_code == 200
    assert client.post(f"{DIST}/exams/{flow['exam']['id']}/packages", json={}).status_code == 409


def test_only_the_exam_controller_distributes(client, auth, anon, flow):
    assert decide(client, auth, "trustee3", flow["round_id"]).status_code == 200
    url = f"{DIST}/exams/{flow['exam']['id']}/packages"
    assert anon.post(url, json={}).status_code == 401
    for who in ("admin", "auditor", "trustee1", "centre.online", "setter01"):
        assert client.post(url, json={}, headers=auth(who)).status_code == 403, who
    # Admin and auditor may watch; centre operators and trustees may not.
    assert client.get(f"{DIST}/exams/{flow['exam']['id']}", headers=auth("auditor")).status_code == 200
    assert client.get(f"{DIST}/exams/{flow['exam']['id']}", headers=auth("admin")).status_code == 200
    assert client.get(f"{DIST}/exams/{flow['exam']['id']}", headers=auth("centre.online")).status_code == 403


def test_centres_outside_the_exam_are_refused(client, flow):
    with SessionLocal() as db:
        other = db.scalar(select(Centre.id).where(Centre.id.not_in([flow["online"], flow["online2"], flow["offline"]]))
                          .limit(1))
    r = client.post(f"{DIST}/exams/{flow['exam']['id']}/packages", json={"centre_ids": [other]})
    assert r.status_code == 400 and "not assigned" in r.json()["detail"]


def test_approved_paper_is_distributed_once_per_centre(client, flow):
    url = f"{DIST}/exams/{flow['exam']['id']}/packages"
    r = client.post(url, json={})
    assert r.status_code == 200, r.text
    assert r.json() | {"message": ""} == {"created": 3, "skipped": 0, "online": 2, "offline": 1, "message": ""}
    again = client.post(url, json={}).json()
    assert again["created"] == 0 and again["skipped"] == 3
    o = overview(client, flow)
    assert o["eligible"] and o["total_centres"] == 500 and o["total_online"] == 400 and o["total_offline"] == 100
    assert len(o["centres"]) == 500 and sum(c["assigned"] for c in o["centres"]) == 3
    c = o["counts"]
    assert (c["packaged"], c["pending"], c["awaiting_transfer"], c["verified"], c["transferred"]) == (3, 2, 1, 0, 0)
    online = pkg_for(client, flow, flow["online"])
    offline = pkg_for(client, flow, flow["offline"])
    assert online["status"] == "published" and offline["status"] == "awaiting_transfer"


# ---------- sealing and signatures ----------

def test_packages_are_encrypted_signed_and_bound_to_their_centre(client, flow):
    with SessionLocal() as db:
        pkgs = {p.centre_id: p for p in db.scalars(select(CentrePackage).where(
            CentrePackage.exam_id == flow["exam"]["id"]))}
        pkg, other = pkgs[flow["online"]], pkgs[flow["online2"]]
        blob = svc.file_path(pkg).read_bytes()
        m = pkg.manifest
        # Bytes on disk are sealed: magic header, no readable question text, hash in the manifest.
        assert blob.startswith(svc.MAGIC) and sha256_hex(blob) == m["ciphertext_sha256"] == pkg.ciphertext_sha256
        assert m["exam"]["id"] == flow["exam"]["id"] and m["centre"]["id"] == flow["online"]
        assert m["cipher"] == "AES-256-GCM" and m["approval"]["package_sha256"] == pkg.package_sha256
        # The manifest signature verifies with the published distribution key...
        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(svc.public_key_hex(db)))
        from utils.hashing import canonical_json
        pub.verify(bytes.fromhex(pkg.signature), canonical_json(m).encode())
        # ...and the content decrypts only with the wrapped data key AND this centre's binding.
        kek = svc.master_key(db)
        dk = AESGCM(kek).decrypt(pkg.wrap_nonce, pkg.wrapped_key, f"KAVACH-PKG-KEY|{pkg.code}".encode())
        n = len(svc.MAGIC)
        plain = AESGCM(dk).decrypt(blob[n:n + 12], blob[n + 12:], m["binding"].encode())
        with pytest.raises(InvalidTag):  # moved to another centre's binding: decryption fails
            AESGCM(dk).decrypt(blob[n:n + 12], blob[n + 12:], other.manifest["binding"].encode())
        content = json.loads(plain)
        first_q = content["sections"][0]["questions"][0]["text"]
        assert first_q.encode() not in blob
        # Never an answer key, explanation or master position in what centres receive.
        assert set(content) == {"type", "v", "exam", "centre", "paper_id", "instructions", "sections"}
        assert all(set(q) == {"number", "text", "options"} and len(q["options"]) == 4
                   for s in content["sections"] for q in s["questions"])
        assert "correct_index" not in plain.decode() and "explanation" not in plain.decode()
        assert content["paper_id"] == pkg.variant.code and sum(len(s["questions"]) for s in content["sections"]) == 90
        # Two centres get different variants and different data keys.
        assert other.ciphertext_sha256 != pkg.ciphertext_sha256 and other.wrapped_key != pkg.wrapped_key


# ---------- centre isolation ----------

def test_operators_see_only_their_own_centre(client, auth, flow, second_operator):
    _u, headers2, _cid = second_operator
    mine = client.get(MINE, headers=auth("centre.online")).json()
    assert [p["centre_code"] for p in mine["packages"]] and all(
        p["centre_code"] == mine["centre_code"] for p in mine["packages"])
    theirs = client.get(MINE, headers=headers2).json()
    assert theirs["centre_code"] != mine["centre_code"]
    other_id = theirs["packages"][0]["id"]
    for path in (f"{MINE}/{other_id}/file", f"{MINE}/{other_id}/manifest"):
        assert client.get(path, headers=auth("centre.online")).status_code == 404
    r = client.post(f"{MINE}/{other_id}/verify", headers=auth("centre.online"),
                    json={"ciphertext_sha256": "0" * 64, "size": 1, "client_signature": "valid"})
    assert r.status_code == 404
    # Every refused attempt is recorded with the operator's identity.
    with SessionLocal() as db:
        denied = list(db.scalars(select(PackageEvent).where(PackageEvent.package_id == other_id,
                                                           PackageEvent.kind == "denied")))
        assert len(denied) == 3 and all(e.actor.startswith("centre.online") and e.user_id for e in denied)
        assert db.scalar(select(AuditLog).where(AuditLog.action == "Package access refused: wrong centre",
                                                AuditLog.target == theirs["packages"][0]["code"]))


def test_other_roles_cannot_use_the_centre_download_api(client, auth, anon):
    assert anon.get(MINE).status_code == 401
    for who in ("controller", "admin", "auditor", "trustee1", "setter01"):
        assert client.get(MINE, headers=auth(who)).status_code == 403, who


def test_offline_centre_is_not_delivered_until_transfer_is_recorded(client, auth, flow):
    offline = pkg_for(client, flow, flow["offline"])
    # The offline operator can see the package but not download it over the network.
    assert client.get(f"{MINE}/{offline['id']}/file", headers=auth("centre.offline")).status_code == 409
    assert overview(client, flow)["counts"]["transferred"] == 0
    online = pkg_for(client, flow, flow["online"])
    assert client.post(f"{DIST}/packages/{online['id']}/transfer",
                       json={"medium": "courier", "reference": "AWB-1"}).status_code == 409
    assert client.post(f"{DIST}/packages/{offline['id']}/transfer", headers=auth("centre.offline"),
                       json={"medium": "courier", "reference": "AWB-1"}).status_code == 403
    r = client.post(f"{DIST}/packages/{offline['id']}/transfer",
                    json={"medium": "secure-usb", "reference": "Seal no. 44821, handed to centre head"})
    assert r.status_code == 200 and r.json()["status"] == "transferred"
    assert client.post(f"{DIST}/packages/{offline['id']}/transfer",
                       json={"medium": "courier", "reference": "again"}).status_code == 409
    assert overview(client, flow)["counts"]["transferred"] == 1


# ---------- download and verification ----------

def test_verify_needs_a_complete_download(client, flow, second_operator):
    pkg = pkg_for(client, flow, flow["online2"])
    r = client.post(f"{MINE}/{pkg['id']}/verify", headers=second_operator[1],
                    json={"ciphertext_sha256": "0" * 64, "size": 1, "client_signature": "valid"})
    assert r.status_code == 409


def test_interrupted_download_resumes_safely(client, auth, flow):
    h = auth("centre.online")
    pkg = pkg_for(client, flow, flow["online"])
    url = f"{MINE}/{pkg['id']}/file"
    first = client.get(url, headers=h | {"Range": "bytes=0-99"})
    assert first.status_code == 206 and first.headers["content-range"] == f"bytes 0-99/{pkg['size_bytes']}"
    etag = first.headers["etag"]
    assert etag == f'"{pkg["ciphertext_sha256"]}"' and len(first.content) == 100
    mid = pkg_for(client, flow, flow["online"])
    assert mid["status"] == "downloading" and mid["downloaded_at"] is None  # connection "dropped" here
    rest = client.get(url, headers=h | {"Range": "bytes=100-", "If-Range": etag})
    assert rest.status_code == 206
    assert sha256_hex(first.content + rest.content) == pkg["ciphertext_sha256"]
    done = pkg_for(client, flow, flow["online"])
    assert done["status"] == "downloaded" and done["downloaded_at"]
    # A stale If-Range (the package changed) returns the whole file instead of a mismatched tail.
    stale = client.get(url, headers=h | {"Range": "bytes=100-", "If-Range": '"' + "0" * 64 + '"'})
    assert stale.status_code == 200 and len(stale.content) == pkg["size_bytes"]
    assert client.get(url, headers=h | {"Range": f"bytes={pkg['size_bytes']}-"}).status_code == 416


def test_corrupted_copy_fails_then_good_copy_makes_the_centre_ready(client, auth, flow):
    h = auth("centre.online")
    pkg = pkg_for(client, flow, flow["online"])
    blob = download(client, h, pkg["id"])
    bad = verify(client, h, pkg["id"], blob[:-1] + bytes([blob[-1] ^ 1]))
    assert bad.status_code == 200 and bad.json()["ok"] is False and bad.json()["status"] == "failed"
    assert "Downloaded bytes match" in pkg_for(client, flow, flow["online"])["failure_reason"]
    assert overview(client, flow)["counts"]["failed"] == 1
    # Safe retry: download again and verify the intact copy.
    blob = download(client, h, pkg["id"])
    good = verify(client, h, pkg["id"], blob)
    body = good.json()
    assert body["ok"] and body["ready"] and body["status"] == "verified", body
    assert all(c["ok"] for c in body["checks"]) and len(body["checks"]) == 9
    assert client.get(MINE, headers=h).json()["ready"] is True
    # The verification response never carries an answer key or data key.
    assert "correct_index" not in good.text and "wrapped" not in good.text
    # A verified package cannot be reissued.
    assert client.post(f"{DIST}/packages/{pkg['id']}/retry", json={"reason": "no reason"}).status_code == 409


def test_tampered_file_on_the_server_fails_verification(client, flow, second_operator):
    _u, h, _cid = second_operator
    pkg = pkg_for(client, flow, flow["online2"])
    blob = download(client, h, pkg["id"])
    with SessionLocal() as db:
        path = svc.file_path(db.get(CentrePackage, pkg["id"]))
    tampered = bytearray(path.read_bytes())
    tampered[-5] ^= 0xFF
    path.write_bytes(bytes(tampered))
    r = verify(client, h, pkg["id"], blob).json()  # the client honestly reports the signed hash
    failed = {c["name"] for c in r["checks"] if not c["ok"]}
    assert r["status"] == "failed" and "SHA-256 matches manifest" in failed
    assert "Sealed content intact (AES-256-GCM)" in failed
    path.write_bytes(blob)  # restore for the next tests


def test_invalid_signature_fails_verification(client, flow, second_operator):
    _u, h, _cid = second_operator
    pkg = pkg_for(client, flow, flow["online2"])
    with SessionLocal() as db:
        row = db.get(CentrePackage, pkg["id"])
        original = row.signature
        row.signature = ("00" if original[:2] != "00" else "11") + original[2:]
        db.commit()
    blob = download(client, h, pkg["id"])
    r = verify(client, h, pkg["id"], blob).json()
    assert not r["ok"] and {c["name"] for c in r["checks"] if not c["ok"]} == {"Ed25519 manifest signature"}
    with SessionLocal() as db:
        db.get(CentrePackage, pkg["id"]).signature = original
        db.commit()


def test_substituted_package_from_another_centre_is_rejected(client, auth, flow, second_operator):
    """Swap in centre A's sealed file (and even its manifest) for centre B: B's checks fail."""
    _u, h, _cid = second_operator
    target = pkg_for(client, flow, flow["online2"])
    source = pkg_for(client, flow, flow["online"])
    with SessionLocal() as db:
        t, s = db.get(CentrePackage, target["id"]), db.get(CentrePackage, source["id"])
        t_path, saved = svc.file_path(t), svc.file_path(t).read_bytes()
        saved_manifest, saved_sig, saved_hash = dict(t.manifest), t.signature, t.ciphertext_sha256
        t_path.write_bytes(svc.file_path(s).read_bytes())
        t.manifest, t.signature, t.ciphertext_sha256 = s.manifest, s.signature, s.ciphertext_sha256
        db.commit()
    blob = download(client, h, target["id"])
    r = verify(client, h, target["id"], blob).json()
    failed = {c["name"] for c in r["checks"] if not c["ok"]}
    assert not r["ok"] and "Exam ID and centre ID" in failed  # signed, but for another centre
    assert "Sealed content intact (AES-256-GCM)" in failed
    with SessionLocal() as db:
        t = db.get(CentrePackage, target["id"])
        t.manifest, t.signature, t.ciphertext_sha256 = saved_manifest, saved_sig, saved_hash
        db.commit()
    t_path.write_bytes(saved)


def test_controller_reissues_a_failed_package(client, auth, flow, second_operator):
    _u, h, _cid = second_operator
    old = pkg_for(client, flow, flow["online2"])
    assert old["status"] == "failed"
    assert client.post(f"{DIST}/packages/{old['id']}/retry", headers=h, json={"reason": "retry"}).status_code == 403
    assert client.post(f"{DIST}/packages/{old['id']}/retry", json={"reason": "x"}).status_code == 422
    r = client.post(f"{DIST}/packages/{old['id']}/retry", json={"reason": "Verification failed at the centre"})
    assert r.status_code == 200, r.text
    new = r.json()
    assert new["attempt"] == 2 and new["code"].endswith("-A2") and new["status"] == "published"
    assert new["ciphertext_sha256"] != old["ciphertext_sha256"]  # fresh data key and nonce
    # The replaced package is no longer served.
    assert client.get(f"{MINE}/{old['id']}/file", headers=h).status_code == 410
    with SessionLocal() as db:
        assert not (Path(db.get(CentrePackage, old["id"]).file_name) and
                    svc.file_path(db.get(CentrePackage, old["id"])).exists())
    blob = download(client, h, new["id"])
    assert verify(client, h, new["id"], blob).json()["ready"] is True
    c = overview(client, flow)["counts"]
    assert (c["verified"], c["failed"], c["transferred"], c["packaged"]) == (2, 0, 1, 3)


def test_distribution_is_audited(client, flow):
    with SessionLocal() as db:
        actions = set(db.scalars(select(AuditLog.action).where(AuditLog.category.in_(("distribution", "security")))))
        events = list(db.scalars(select(PackageEvent).join(CentrePackage)
                                 .where(CentrePackage.exam_id == flow["exam"]["id"])))
    for a in ("Centre packages built", "Package download started", "Package download completed",
              "Centre package verified — centre READY", "Centre package verification failed",
              "Centre package reissued", "Offline package transfer recorded", "Package access refused: wrong centre"):
        assert a in actions, a
    kinds = {e.kind for e in events}
    assert {"built", "download", "verify", "denied", "transfer", "retry"} <= kinds
    downloads = [e for e in events if e.kind == "download"]
    assert any(e.outcome == "partial" and e.range_start == 0 for e in downloads)
    assert all(e.user_id and e.actor for e in downloads)
    assert client.get(f"{DIST}/exams/{flow['exam']['id']}").json()["events"]


def test_operator_accounts_are_one_per_centre(client, second_operator):
    username, h, cid = second_operator
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == username))
        assert user.centre_id == cid and user.role.code == "CENTRE_OPERATOR"
        # Running it again for a staffed centre creates nothing.
        assert accounts.create_centre_operators(db, [cid]) == []
    assert client.get("/api/centre/overview", headers=h).json()["code"] == username.removeprefix("op.").upper()


@pytest.mark.skipif(not settings.is_sqlite, reason="SQLite's forward-only init_db; PostgreSQL uses Alembic")
def test_startup_recreates_a_missing_index():
    """init_db adds indexes that an existing table lacks (create_all skips them)."""
    from database import engine, init_db
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP INDEX uq_package_active")
    init_db()
    with engine.begin() as conn:
        names = {r[1] for r in conn.exec_driver_sql("PRAGMA index_list(centre_packages)")}
    assert "uq_package_active" in names
