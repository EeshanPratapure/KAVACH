"""KAVACH AIRLOCK (Phase 8): pre-authorised, dual-custody offline release.

Trustee Authorization Capsule (TAC) — issue_capsule():
- Built only for an offline centre's live package whose paper passes approvals.release_eligible.
- Binds exam ID, centre ID, paper and variant ID, the package ciphertext SHA-256, the approval round
  and its package hash, and the release policy (not_before / not_after, one release, dual custody).
- Carries the approval evidence: every approving trustee's exact signed decision text, signature and
  public key, so the vault can re-check 3-of-5 offline. All evidence must be for the same round and
  package hash (the same unchanged paper version).
- Carries the package data key split into two random halves (XOR). Each half is encrypted to one
  custodian's P-256 public key (ephemeral ECDH + HKDF-SHA256 + AES-256-GCM). Neither custodian, and
  not the vault on its own, can recover the key without the other.
- The whole manifest is signed with the KAVACH distribution Ed25519 key, which the vault pins.

The server never sees custodian private keys or passphrases. Limits are honest: the backend holds
the package key (it built the package), and a disconnected centre learns about a revocation only at
its next connection or authorised transfer.
"""

import json
import os
from datetime import datetime, timedelta, timezone

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config import settings
from models import (AirlockEvent, ApprovalRound, AuthorizationCapsule, Centre, CentrePackage, CustodianKey, Exam,
                    Trustee, TrusteeDecision, User, VaultDevice)
from services import approvals as appr
from services import distribution as dist
from services import signing
from utils.hashing import canonical_json, sha256_hex

CAPSULE_TYPE = "KAVACH-TAC"
REVOCATION_TYPE = "KAVACH-TAC-REVOCATION"
TIME_TYPE = "KAVACH-TIME"
TRUSTEES_TYPE = "KAVACH-TRUSTEES"
EVENT_TYPE = "KAVACH-AIRLOCK-EVENT"
CUSTODY_SCHEME = "XOR-2of2 / ECDH-P256 + HKDF-SHA256 + AES-256-GCM"
SLOTS = ("A", "B")
GENESIS = "0" * 64
HKDF_SALT = bytes(32)


def now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt: datetime) -> str:
    return signing.as_utc(dt).replace(microsecond=0).isoformat()


def share_info(capsule_code: str, slot: str, custodian_key_id: str) -> bytes:
    return f"KAVACH-TAC-SHARE|{capsule_code}|{slot}|{custodian_key_id}".encode()


# ---------- keys from the browser ----------

def parse_p256(public_hex: str) -> ec.EllipticCurvePublicKey:
    try:
        raw = bytes.fromhex(public_hex)
        if len(raw) != 65 or raw[0] != 4:
            raise ValueError
        return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
    except ValueError as exc:
        raise HTTPException(422, "The custodian public key must be an uncompressed P-256 point (hex).") from exc


def parse_ed25519(public_hex: str) -> Ed25519PublicKey:
    try:
        raw = bytes.fromhex(public_hex)
        if len(raw) != 32:
            raise ValueError
        return Ed25519PublicKey.from_public_bytes(raw)
    except ValueError as exc:
        raise HTTPException(422, "The vault device key must be a 32-byte Ed25519 public key (hex).") from exc


def key_id(public_hex: str) -> str:
    return sha256_hex(bytes.fromhex(public_hex))[:16]


# ---------- signed documents (distribution key) ----------

def sign_doc(db: Session, body: dict) -> tuple[str, str]:
    """Return (canonical JSON text, Ed25519 signature hex) — the vault verifies the exact text."""
    text = canonical_json(body)
    return text, dist.signing_key(db).sign(text.encode("utf-8")).hex()


def signed_time(db: Session, centre: Centre) -> dict:
    text, sig = sign_doc(db, {"type": TIME_TYPE, "v": 1, "at": iso(now()), "centre": centre.code})
    return {"time_json": text, "signature": sig}


# ---------- devices and custodians ----------

def offline_centre(user: User) -> Centre:
    c = user.centre
    if c is None:
        raise HTTPException(403, "This account is not linked to an examination centre.")
    if c.mode != "offline":
        raise HTTPException(409, "AIRLOCK is for offline centres. Online centres verify packages on the Centre Desk.")
    return c


def active_device(db: Session, centre_id: int) -> VaultDevice | None:
    return db.scalar(select(VaultDevice).where(VaultDevice.centre_id == centre_id, VaultDevice.revoked_at.is_(None)))


def custodians(db: Session, centre_id: int) -> list[CustodianKey]:
    return list(db.scalars(select(CustodianKey).where(CustodianKey.centre_id == centre_id,
                                                      CustodianKey.revoked_at.is_(None)).order_by(CustodianKey.slot)))


def active_capsule(db: Session, centre_id: int) -> AuthorizationCapsule | None:
    return db.scalar(select(AuthorizationCapsule).where(AuthorizationCapsule.centre_id == centre_id,
                                                        AuthorizationCapsule.status == "active")
                     .order_by(AuthorizationCapsule.id.desc()).limit(1))


def register_device(db: Session, user: User, public_hex: str) -> tuple[VaultDevice, VaultDevice | None]:
    centre = offline_centre(user)
    parse_ed25519(public_hex)
    kid = key_id(public_hex)
    current = active_device(db, centre.id)
    if current and current.key_id == kid:
        return current, None
    if db.scalar(select(VaultDevice.id).where(VaultDevice.key_id == kid)):
        raise HTTPException(409, "This device key is already registered.")
    replaced = None
    if current:
        current.revoked_at, replaced = now(), current
        db.flush()
    dev = VaultDevice(centre_id=centre.id, public_key=public_hex, key_id=kid, registered_by_user_id=user.id,
                      registered_by=f"{user.username} ({user.role.name})", registered_at=now())
    db.add(dev)
    centre.device_fingerprint = kid
    db.flush()
    return dev, replaced


def enrol_custodian(db: Session, user: User, public_hex: str, device_key_id: str) -> CustodianKey:
    centre = offline_centre(user)
    parse_p256(public_hex)
    dev = active_device(db, centre.id)
    if dev is None or dev.key_id != device_key_id:
        raise HTTPException(409, "Register this centre's AIRLOCK vault first; custodians enrol on the vault device.")
    if active_capsule(db, centre.id):
        raise HTTPException(409, "An authorization capsule is active for this centre. Ask the Exam Controller to "
                                 "revoke it before custodians change.")
    current = custodians(db, centre.id)
    mine = next((k for k in current if k.user_id == user.id), None)
    if mine:
        mine.revoked_at = now()  # re-enrolment replaces this custodian's own key, same slot
        slot = mine.slot
        db.flush()
    else:
        taken = {k.slot for k in current}
        free = [s for s in SLOTS if s not in taken]
        if not free:
            raise HTTPException(409, "Both custodian slots are taken by other operators of this centre.")
        slot = free[0]
    key = CustodianKey(centre_id=centre.id, user_id=user.id, slot=slot, public_key=public_hex,
                       key_id=key_id(public_hex), device_key_id=device_key_id, created_at=now())
    db.add(key)
    db.flush()
    return key


# ---------- capsules ----------

def approval_evidence(db: Session, rnd: ApprovalRound) -> list[dict]:
    """Each approving trustee's exact signed decision, verified here before it is included."""
    out = []
    rows = db.scalars(select(TrusteeDecision).where(TrusteeDecision.round_id == rnd.id,
                                                    TrusteeDecision.decision == "approve")
                      .order_by(TrusteeDecision.id))
    for d in rows:
        t = db.get(Trustee, d.trustee_id)
        p = json.loads(d.payload)
        if (signing.verify(t.public_key, d.payload, d.signature) and p.get("round") == rnd.code
                and p.get("package_sha256") == rnd.package_sha256 and p.get("decision") == "approve"):
            out.append({"trustee": t.code, "name": t.name, "public_key": t.public_key,
                        "key_id": signing.key_id(t.public_key), "payload": d.payload, "signature": d.signature})
    return out


def _wrap_share(code: str, slot: str, custodian: CustodianKey, share: bytes) -> dict:
    eph = ec.generate_private_key(ec.SECP256R1())
    secret = eph.exchange(ec.ECDH(), parse_p256(custodian.public_key))
    info = share_info(code, slot, custodian.key_id)
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=HKDF_SALT, info=info).derive(secret)
    nonce = os.urandom(12)
    return {
        "slot": slot, "user": custodian.user.username, "name": custodian.user.full_name,
        "key_id": custodian.key_id, "public_key": custodian.public_key,
        "ephemeral_public_key": eph.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint).hex(),
        "nonce": nonce.hex(), "wrapped_share": AESGCM(key).encrypt(nonce, share, info).hex(),
    }


def data_key(db: Session, pkg: CentrePackage) -> bytes:
    return AESGCM(dist.master_key(db)).decrypt(pkg.wrap_nonce, pkg.wrapped_key, f"KAVACH-PKG-KEY|{pkg.code}".encode())


def release_window(exam: Exam) -> tuple[datetime, datetime]:
    start = signing.as_utc(exam.exam_date)
    return (start - timedelta(minutes=settings.airlock_release_lead_minutes),
            start + timedelta(minutes=exam.duration_minutes + settings.airlock_release_grace_minutes))


def issue_capsule(db: Session, exam: Exam, pkg: CentrePackage, actor: str) -> AuthorizationCapsule:
    paper, rnd = dist.require_release(db, exam)
    if pkg.mode != "offline" or pkg.status == "superseded" or pkg.paper_id != paper.id:
        raise HTTPException(409, "Capsules are issued for an offline centre's current package of the released paper.")
    if pkg.round_id != rnd.id or pkg.package_sha256 != rnd.package_sha256:
        raise HTTPException(409, "This package was sealed under a different approval round; reissue the package.")
    keys = {k.slot: k for k in custodians(db, pkg.centre_id)}
    if set(keys) != set(SLOTS) or keys["A"].user_id == keys["B"].user_id:
        raise HTTPException(409, f"{pkg.centre.code} needs two enrolled custodians (A and B) before a capsule can be issued.")
    if db.scalar(select(AuthorizationCapsule.id).where(AuthorizationCapsule.package_id == pkg.id,
                                                       AuthorizationCapsule.status == "active")):
        raise HTTPException(409, f"{pkg.centre.code} already has an active capsule.")
    evidence = approval_evidence(db, rnd)
    if len({e["trustee"] for e in evidence}) < rnd.required:
        raise HTTPException(409, "Fewer than 3 verifiable trustee approvals — no capsule can be issued.")

    n = db.scalar(select(func.count()).select_from(AuthorizationCapsule)
                  .where(AuthorizationCapsule.package_id == pkg.id)) or 0
    code = f"TAC-{pkg.variant.code}-{n + 1}"
    dek = data_key(db, pkg)
    share_a = os.urandom(32)
    share_b = bytes(x ^ y for x, y in zip(dek, share_a))
    not_before, not_after = release_window(exam)
    issued = now()
    m = pkg.manifest
    manifest = {
        "type": CAPSULE_TYPE, "v": 1, "capsule": code, "issued_at": iso(issued),
        "exam": {"id": exam.id, "code": exam.code, "name": exam.name, "date": iso(exam.exam_date),
                 "duration_minutes": exam.duration_minutes},
        "centre": {"id": pkg.centre.id, "code": pkg.centre.code, "name": pkg.centre.name, "mode": pkg.centre.mode},
        "paper": {"code": paper.code, "sha256": paper.sha256, "variant": pkg.variant.code},
        "package": {"id": pkg.id, "code": pkg.code, "ciphertext_sha256": pkg.ciphertext_sha256,
                    "content_sha256": pkg.content_sha256, "size": pkg.size_bytes, "binding": m["binding"],
                    "layout": m["layout"], "cipher": dist.CIPHER},
        "approval": {"round": rnd.code, "round_id": rnd.id, "package_sha256": rnd.package_sha256,
                     "required": rnd.required, "total_trustees": 5, "evidence": evidence},
        "policy": {"not_before": iso(not_before), "not_after": iso(not_after), "max_releases": 1,
                   "dual_custody": True, "custodian_time_attestation": True,
                   "clock": "Device clock checked against the latest signed KAVACH time; custodians confirm the "
                            "exam start on an independent clock.",
                   "revocation": "Honoured when a signed revocation notice reaches the vault (sync or transfer)."},
        "custody": {"scheme": CUSTODY_SCHEME,
                    "custodians": [_wrap_share(code, "A", keys["A"], share_a), _wrap_share(code, "B", keys["B"], share_b)]},
        "signing_key_id": dist.key_id(dist.public_key_hex(db)),
    }
    _text, sig = sign_doc(db, manifest)
    cap = AuthorizationCapsule(
        code=code, package_id=pkg.id, centre_id=pkg.centre_id, exam_id=exam.id, round_id=rnd.id, status="active",
        manifest=manifest, signature=sig, signing_key_id=manifest["signing_key_id"], not_before=not_before,
        not_after=not_after, issued_by=actor, issued_at=issued)
    db.add(cap)
    db.flush()
    return cap


def capsule_doc(cap: AuthorizationCapsule) -> dict:
    return {"capsule_id": cap.id, "code": cap.code, "manifest_json": canonical_json(cap.manifest),
            "signature": cap.signature, "signing_key_id": cap.signing_key_id}


def revoke(db: Session, cap: AuthorizationCapsule, actor: str, reason: str) -> None:
    if cap.status != "active":
        raise HTTPException(409, "This capsule is not active.")
    when = now()
    body = {"type": REVOCATION_TYPE, "v": 1, "capsule": cap.code, "centre": cap.manifest["centre"]["code"],
            "exam": cap.manifest["exam"]["code"], "revoked_at": iso(when), "reason": reason}
    _text, sig = sign_doc(db, body)
    cap.status, cap.revoked_at, cap.revoked_by, cap.revoke_reason = "revoked", when, actor, reason
    cap.revocation, cap.revocation_signature = body, sig


def revoke_for_package(db: Session, pkg: CentrePackage, actor: str, reason: str) -> AuthorizationCapsule | None:
    cap = db.scalar(select(AuthorizationCapsule).where(AuthorizationCapsule.package_id == pkg.id,
                                                       AuthorizationCapsule.status == "active"))
    if cap is not None:
        revoke(db, cap, actor, reason)
    return cap


def revocation_docs(db: Session, centre_id: int) -> list[dict]:
    rows = db.scalars(select(AuthorizationCapsule).where(AuthorizationCapsule.centre_id == centre_id,
                                                         AuthorizationCapsule.status == "revoked"))
    return [{"notice_json": canonical_json(c.revocation), "signature": c.revocation_signature} for c in rows if c.revocation]


# ---------- audit synchronisation ----------

def _parse_time(value) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def ingest(db: Session, dev: VaultDevice, user: User, events: list[dict]) -> dict:
    """Verify and store the vault's events in chain order. Already-synchronised events are reported as
    duplicates and never stored twice; the first bad or out-of-order event stops the batch."""
    pub = parse_ed25519(dev.public_key)
    accepted, duplicates, rejected, effects = [], [], [], []
    for item in sorted(events, key=lambda e: _seq_of(e)):
        body_text, sig = item.get("body", ""), item.get("signature", "")
        try:
            body = json.loads(body_text)
        except ValueError:
            rejected.append({"id": "", "reason": "Not JSON"})
            break
        eid = str(body.get("id", ""))
        if db.scalar(select(AirlockEvent.id).where(AirlockEvent.event_id == eid)):
            duplicates.append(eid)
            continue
        try:
            pub.verify(bytes.fromhex(sig), body_text.encode("utf-8"))
        except (InvalidSignature, ValueError):
            rejected.append({"id": eid, "reason": "Device signature does not verify"})
            break
        if body.get("type") != EVENT_TYPE or body.get("device") != dev.key_id or body.get("centre") != dev.centre.code:
            rejected.append({"id": eid, "reason": "Event is for another device or centre"})
            break
        if body.get("seq") != dev.last_seq + 1 or body.get("prev_hash") != dev.last_hash:
            rejected.append({"id": eid, "reason": f"Out of order: expected event {dev.last_seq + 1}"})
            break
        h = sha256_hex(body_text)
        db.add(AirlockEvent(device_id=dev.id, centre_id=dev.centre_id, event_id=eid, seq=body["seq"],
                            kind=str(body.get("kind", ""))[:40], body=body_text, hash=h, prev_hash=body["prev_hash"],
                            signature=sig, device_time=_parse_time(body.get("at")),
                            capsule_code=str((body.get("data") or {}).get("capsule", ""))[:48],
                            received_at=now(), received_by=f"{user.username} ({user.role.name})"))
        dev.last_seq, dev.last_hash = body["seq"], h
        accepted.append(eid)
        effects.append((body, h))
    dev.last_sync_at = now()
    db.flush()
    return {"accepted": accepted, "duplicates": duplicates, "rejected": rejected, "effects": effects}


def _seq_of(item: dict) -> int:
    try:
        return int(json.loads(item.get("body", "{}")).get("seq", 0))
    except (ValueError, TypeError):
        return 0


def apply_effect(db: Session, dev: VaultDevice, body: dict, event_hash: str) -> tuple[str, str, str] | None:
    """Mirror a synchronised vault event onto the central records. Returns (category, action, severity)
    for the hash-chained audit log, or None if the event is routine."""
    kind, data = body.get("kind"), body.get("data") or {}
    cap = db.scalar(select(AuthorizationCapsule).where(AuthorizationCapsule.code == data.get("capsule"))) \
        if data.get("capsule") else None
    if cap is not None and cap.centre_id != dev.centre_id:
        return ("security", "AIRLOCK event names another centre's capsule", "critical")
    at = _parse_time(body.get("at"))
    if kind == "provisioned" and cap is not None:
        cap.provisioned_at = cap.provisioned_at or at
        pkg = db.get(CentrePackage, cap.package_id)
        if pkg and pkg.status == "awaiting_transfer":
            pkg.status, pkg.transferred_at = "transferred", at or now()
            pkg.transfer_medium = "airlock-" + str(data.get("package_channel", "file"))
            pkg.transfer_reference = f"Signed provisioning receipt {event_hash[:16]}"
            pkg.transferred_by = f"AIRLOCK vault {dev.key_id}"
        return ("distribution", "AIRLOCK provisioning receipt", "info")
    if kind == "released" and cap is not None:
        cap.released_at = cap.released_at or at
        cap.released_by = f"A: {data.get('custodian_a', '')} · B: {data.get('custodian_b', '')}"
        if at is None or at < signing.as_utc(cap.not_before) or at > signing.as_utc(cap.not_after):
            cap.release_flag = "Device time of release is outside the release policy window"
            return ("security", "AIRLOCK release outside policy window (device time)", "critical")
        return ("distribution", "AIRLOCK paper released under dual custody", "warning")
    if kind in ("custodian_confirmed",):
        return ("distribution", "AIRLOCK custodian confirmed", "info")
    if kind in ("release_refused", "verification_failed", "provisioning_rejected", "custodian_failed",
                "clock_anomaly", "revocation_applied"):
        return ("security", f"AIRLOCK {kind.replace('_', ' ')}", "warning" if kind == "revocation_applied" else "critical")
    if kind == "reopened":
        return ("security", "AIRLOCK paper re-opened under dual custody", "warning")
    return None
