"""A Python model of the AIRLOCK browser vault (frontend/services/airlock/*), used by the tests.

It performs exactly the checks the browser vault performs, with no network: everything it needs comes
from the trust bundle pinned at registration, the capsule, the package file and the custodians'
passphrases. Keeping it here proves the protocol end to end on the backend side.
"""

import json
import os
import uuid
from datetime import datetime, timezone

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from utils.hashing import sha256_hex

MAGIC = b"KVPKG1"


class Refused(Exception):
    pass


def _ed_ok(pub_hex: str, text: str, sig_hex: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(pub_hex)).verify(bytes.fromhex(sig_hex), text.encode())
        return True
    except (InvalidSignature, ValueError):
        return False


def _t(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class Vault:
    def __init__(self, centre_code: str, centre_id: int):
        self.centre_code, self.centre_id = centre_code, centre_id
        self.device = Ed25519PrivateKey.generate()
        self.device_pub = self.device.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
        self.device_id = sha256_hex(bytes.fromhex(self.device_pub))[:16]
        self.trust: dict | None = None
        self.time_floor: datetime | None = None
        self.custodian_keys: dict[str, dict] = {}  # slot -> {salt, nonce, wrapped, key_id, user}
        self.capsule: dict | None = None
        self.capsule_text = ""
        self.package: bytes | None = None
        self.revoked: set[str] = set()
        self.release: dict | None = None
        self.confirmed: dict[str, bytes] = {}
        self.events: list[dict] = []
        self.synced_seq = 0

    # ---- audit chain ----
    def log(self, kind: str, data: dict, at: datetime) -> dict:
        prev = self.events[-1]["hash"] if self.events else "0" * 64
        body = json.dumps({"type": "KAVACH-AIRLOCK-EVENT", "v": 1, "id": str(uuid.uuid4()), "seq": len(self.events) + 1,
                           "prev_hash": prev, "device": self.device_id, "centre": self.centre_code, "kind": kind,
                           "at": at.isoformat(), "data": data}, separators=(",", ":"))
        ev = {"body": body, "signature": self.device.sign(body.encode()).hex(), "hash": sha256_hex(body)}
        self.events.append(ev)
        return ev

    def pending(self) -> list[dict]:
        return [{"body": e["body"], "signature": e["signature"]} for e in self.events[self.synced_seq:]]

    # ---- trust and time ----
    def pin(self, trust: dict) -> None:
        """First contact pins the distribution key (trust on first use, at registration). Later refreshes
        must carry the same key, and trustee keys are taken only from the list signed by it."""
        if self.trust is None:
            self.trust = {"distribution_public_key": trust["distribution_public_key"], "trustees": []}
        elif trust["distribution_public_key"] != self.trust["distribution_public_key"]:
            raise Refused("distribution key differs from the pinned key")
        if not _ed_ok(self.trust["distribution_public_key"], trust["trustees_json"], trust["trustees_signature"]):
            raise Refused("trustee list signature invalid")
        self.trust["trustees"] = json.loads(trust["trustees_json"])["trustees"]
        self.accept_time(trust["time"])

    def accept_time(self, signed: dict) -> None:
        if not _ed_ok(self.trust["distribution_public_key"], signed["time_json"], signed["signature"]):
            raise Refused("signed time does not verify")
        at = _t(json.loads(signed["time_json"])["at"])
        self.time_floor = max(self.time_floor, at) if self.time_floor else at

    def apply_revocations(self, docs: list[dict], now: datetime) -> int:
        n = 0
        for d in docs:
            if not _ed_ok(self.trust["distribution_public_key"], d["notice_json"], d["signature"]):
                continue  # an unsigned or forged notice is ignored
            notice = json.loads(d["notice_json"])
            if notice.get("centre") == self.centre_code and notice["capsule"] not in self.revoked:
                self.revoked.add(notice["capsule"])
                self.log("revocation_applied", {"capsule": notice["capsule"], "reason": notice.get("reason")}, now)
                n += 1
        return n

    # ---- custodians ----
    def enrol(self, slot: str, user: str, passphrase: str) -> str:
        priv = ec.generate_private_key(ec.SECP256R1())
        pub = priv.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint).hex()
        salt, nonce = os.urandom(16), os.urandom(12)
        kek = PBKDF2HMAC(hashes.SHA256(), 32, salt, 210_000).derive(passphrase.encode())
        raw = priv.private_numbers().private_value.to_bytes(32, "big")
        self.custodian_keys[slot] = {"salt": salt, "nonce": nonce, "wrapped": AESGCM(kek).encrypt(nonce, raw, None),
                                     "key_id": sha256_hex(bytes.fromhex(pub))[:16], "user": user}
        return pub

    def _private(self, slot: str, passphrase: str) -> ec.EllipticCurvePrivateKey:
        k = self.custodian_keys[slot]
        kek = PBKDF2HMAC(hashes.SHA256(), 32, k["salt"], 210_000).derive(passphrase.encode())
        try:
            raw = AESGCM(kek).decrypt(k["nonce"], k["wrapped"], None)
        except InvalidTag as exc:
            raise Refused("wrong passphrase") from exc
        return ec.derive_private_key(int.from_bytes(raw, "big"), ec.SECP256R1())

    # ---- verification ----
    def check_capsule(self, text: str, signature: str, now: datetime, *, for_release: bool = False) -> dict:
        if not _ed_ok(self.trust["distribution_public_key"], text, signature):
            raise Refused("capsule signature invalid")
        m = json.loads(text)
        if m.get("type") != "KAVACH-TAC" or m["centre"]["code"] != self.centre_code or m["centre"]["id"] != self.centre_id:
            raise Refused("capsule is for another centre")
        appr = m["approval"]
        pinned = {t["code"]: t["public_key"] for t in self.trust["trustees"]}
        valid = set()
        for e in appr["evidence"]:
            p = json.loads(e["payload"])
            if (pinned.get(e["trustee"]) == e["public_key"] and _ed_ok(e["public_key"], e["payload"], e["signature"])
                    and p["trustee"] == e["trustee"] and p["decision"] == "approve" and p["round"] == appr["round"]
                    and p["package_sha256"] == appr["package_sha256"] and p["exam"] == m["exam"]["code"]
                    and p["paper"] == m["paper"]["code"]):
                valid.add(e["trustee"])
        if len(valid) < max(3, appr["required"]):
            raise Refused(f"only {len(valid)} valid trustee approvals")
        if m["capsule"] in self.revoked:
            raise Refused("capsule revoked")
        if for_release:
            if self.time_floor and now < self.time_floor:
                raise Refused("device clock is behind the last signed KAVACH time")
            if now < _t(m["policy"]["not_before"]):
                raise Refused("release window not open yet")
            if now > _t(m["policy"]["not_after"]):
                raise Refused("capsule expired")
        elif now > _t(m["policy"]["not_after"]):
            raise Refused("capsule expired")
        mine = {k["key_id"] for k in self.custodian_keys.values()}
        if {c["key_id"] for c in m["custody"]["custodians"]} != mine:
            raise Refused("capsule custodians do not match this vault")
        return m

    def provision(self, package: bytes, capsule_doc: dict, now: datetime, *, package_channel: str = "download",
                  capsule_channel: str = "download") -> dict:
        try:
            m = self.check_capsule(capsule_doc["manifest_json"], capsule_doc["signature"], now)
            if package[:6] != MAGIC or len(package) != m["package"]["size"]:
                raise Refused("package format or size does not match")
            if sha256_hex(package) != m["package"]["ciphertext_sha256"]:
                raise Refused("package hash does not match the capsule")
        except Refused as exc:
            self.log("provisioning_rejected", {"reason": str(exc)}, now)
            raise
        self.capsule, self.capsule_text, self.capsule_sig, self.package = m, capsule_doc["manifest_json"], \
            capsule_doc["signature"], package
        return self.log("provisioned", {"capsule": m["capsule"], "package": m["package"]["code"],
                                        "ciphertext_sha256": sha256_hex(package), "package_channel": package_channel,
                                        "capsule_channel": capsule_channel}, now)

    # ---- dual custody ----
    def confirm(self, slot: str, passphrase: str, now: datetime) -> None:
        m = self.check_capsule(self.capsule_text, self.capsule_sig, now, for_release=True)
        if self.release is not None:
            self.log("release_refused", {"capsule": m["capsule"], "reason": "already released"}, now)
            raise Refused("already released")
        if self.confirmed and slot in self.confirmed:
            raise Refused("this custodian already confirmed")
        c = next(c for c in m["custody"]["custodians"] if c["slot"] == slot)
        try:
            priv = self._private(slot, passphrase)
        except Refused:
            self.log("custodian_failed", {"capsule": m["capsule"], "slot": slot}, now)
            raise
        eph = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), bytes.fromhex(c["ephemeral_public_key"]))
        info = f"KAVACH-TAC-SHARE|{m['capsule']}|{slot}|{c['key_id']}".encode()
        key = HKDF(hashes.SHA256(), 32, bytes(32), info).derive(priv.exchange(ec.ECDH(), eph))
        self.confirmed[slot] = AESGCM(key).decrypt(bytes.fromhex(c["nonce"]), bytes.fromhex(c["wrapped_share"]), info)
        self.log("custodian_confirmed", {"capsule": m["capsule"], "slot": slot,
                                         "custodian": self.custodian_keys[slot]["user"]}, now)

    def release_paper(self, now: datetime) -> dict:
        m = self.check_capsule(self.capsule_text, self.capsule_sig, now, for_release=True)
        if self.release is not None:
            self.log("release_refused", {"capsule": m["capsule"], "reason": "already released"}, now)
            raise Refused("already released")
        if set(self.confirmed) != {"A", "B"}:
            self.log("release_refused", {"capsule": m["capsule"], "reason": "needs both custodians"}, now)
            raise Refused("needs both custodians")
        dek = bytes(x ^ y for x, y in zip(self.confirmed["A"], self.confirmed["B"]))
        blob = self.package
        try:
            plain = AESGCM(dek).decrypt(blob[6:18], blob[18:], m["package"]["binding"].encode())
        except InvalidTag:
            self.log("verification_failed", {"capsule": m["capsule"], "reason": "decryption failed"}, now)
            raise Refused("decryption failed")
        if sha256_hex(plain) != m["package"]["content_sha256"]:
            raise Refused("content hash mismatch")
        self.release = {"at": now.isoformat()}
        self.log("released", {"capsule": m["capsule"], "custodian_a": self.custodian_keys["A"]["user"],
                              "custodian_b": self.custodian_keys["B"]["user"], "content_sha256": sha256_hex(plain)}, now)
        self.confirmed = {}
        return json.loads(plain)


def utc(dt_iso: str) -> datetime:
    return _t(dt_iso).astimezone(timezone.utc)
