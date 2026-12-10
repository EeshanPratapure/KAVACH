"""Ed25519 signatures for trustee decisions (Phase 6).

Each trustee has one Ed25519 key pair. The private key is created on first use and kept on the
backend in backend/keys/trustees/<code>.ed25519 (git-ignored, never sent to the browser); the public
key is stored in the database so anyone with access can verify a decision.

What a signature proves here: the decision record (round, package hash, trustee, decision, comment,
time, nonce) has not been altered since the backend signed it, immediately after that trustee
authenticated and decided in the portal. Because the backend holds the key (prototype), it does not
prove the trustee's own device signed it — that would need keys held by the trustee (e.g. a
hardware token or WebAuthn). Someone who controls the server could sign on a trustee's behalf.
"""

from datetime import datetime, timezone
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from config import settings
from utils.hashing import canonical_json, sha256_hex

ALGORITHM = "Ed25519"
PAYLOAD_TYPE = "KAVACH-TRUSTEE-DECISION"


def _key_path(trustee_code: str) -> Path:
    safe = "".join(ch for ch in trustee_code if ch.isalnum() or ch in "-_")
    return Path(settings.trustee_key_dir) / f"{safe}.ed25519"


def _public_hex(private: Ed25519PrivateKey) -> str:
    return private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def key_id(public_hex: str) -> str:
    return sha256_hex(bytes.fromhex(public_hex))[:16]


def ensure_key(trustee) -> Ed25519PrivateKey:
    """Load the trustee's private key, creating it (and recording the public key) the first time.

    Refuses to continue if the stored public key and the key file disagree, or if the key file is
    missing after a public key was registered — silently making a new key would let old and new
    signatures be confused."""
    path = _key_path(trustee.code)
    if not path.exists():
        if trustee.public_key:
            raise RuntimeError(f"The signing key for trustee {trustee.code} is missing ({path}). "
                               "Restore it from backup; a new key would not match existing signatures.")
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(path, "xb") as f:  # never overwrite an existing key
                f.write(Ed25519PrivateKey.generate().private_bytes_raw())
        except FileExistsError:
            pass
    raw = path.read_bytes()
    if len(raw) != 32:
        raise RuntimeError(f"Signing key for trustee {trustee.code} at {path} is not 32 bytes.")
    private = Ed25519PrivateKey.from_private_bytes(raw)
    public = _public_hex(private)
    if trustee.public_key is None:
        trustee.public_key = public
    elif trustee.public_key != public:
        raise RuntimeError(f"The signing key file for trustee {trustee.code} does not match the registered "
                           "public key.")
    return private


def as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def decision_payload(*, round_code: str, paper_code: str, exam_code: str, package_sha256: str,
                     trustee_code: str, username: str, decision: str, comment: str,
                     decided_at: datetime, nonce: str) -> str:
    """The exact text that is signed. The comment is included by hash so its full text is covered."""
    return canonical_json({
        "type": PAYLOAD_TYPE,
        "v": 1,
        "round": round_code,
        "paper": paper_code,
        "exam": exam_code,
        "package_sha256": package_sha256,
        "trustee": trustee_code,
        "user": username,
        "decision": decision,
        "comment_sha256": sha256_hex(comment),
        "decided_at": as_utc(decided_at).replace(microsecond=0).isoformat(),
        "nonce": nonce,
    })


def sign(trustee, payload: str) -> tuple[str, str]:
    """Return (signature hex, key id)."""
    private = ensure_key(trustee)
    return private.sign(payload.encode("utf-8")).hex(), key_id(trustee.public_key)


def verify(public_hex: str | None, payload: str, signature_hex: str) -> bool:
    if not public_hex:
        return False
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex)).verify(
            bytes.fromhex(signature_hex), payload.encode("utf-8"))
        return True
    except (InvalidSignature, ValueError):
        return False
