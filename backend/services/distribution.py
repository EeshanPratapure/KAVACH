"""Centre distribution (Phase 7): sealed, signed, centre-bound paper packages.

How a package is made (build_package):
1. Take the centre's own Paper DNA variant (created when the paper was finalised) and write its
   question paper as canonical JSON — questions and shuffled options in that centre's order.
   NO answer key, no explanations and no master positions are included.
2. Encrypt it with AES-256-GCM under a fresh random 256-bit data key. The GCM associated data binds
   the ciphertext to the package, exam, centre, paper, variant and approval round, so a package
   moved to another centre's record cannot be decrypted.
3. Store the data key only wrapped (AES-256-GCM) with the package master key in backend/keys/.
   Centres do NOT receive it in this phase: the package stays sealed until a later key release.
4. Describe the package in a manifest (IDs, hashes, sizes) and sign the manifest with the KAVACH
   distribution Ed25519 key. The centre portal checks the downloaded bytes against the manifest's
   SHA-256 and the signature, then the backend repeats every check (verify_package) before the
   centre is marked READY.

Only papers that pass approvals.release_eligible (3 valid trustee signatures over the current
package hash) can be distributed. Prototype limits: both keys sit on the backend machine, so this
protects against a copied database, a substituted or corrupted package and a wrong-centre download,
not against someone who controls the server.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config import settings
from models import (ApprovalRound, Centre, CentrePackage, Exam, PackageEvent, Paper, PaperDNA, PaperVariant,
                    Topic, User)
from services import approvals as appr
from services import storage
from utils.keyfile import create_once, ensure_creatable, read_key
from services import paper_dna as dna
from services import paper_pdf as pdf
from services import signing
from utils.hashing import canonical_json, sha256_hex

CIPHER = "AES-256-GCM"
SIGNATURE = "Ed25519"
MANIFEST_TYPE = "KAVACH-CENTRE-PACKAGE"
CONTENT_TYPE = "KAVACH-CENTRE-PAPER"
MAGIC = b"KVPKG1"  # file layout: MAGIC | 12-byte nonce | ciphertext+tag
TRANSFER_MEDIA = ("courier", "secure-usb", "hand-delivery", "other")


def now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


# ---------- keys (backend only, git-ignored) ----------

def _packages_exist(db: Session) -> bool:
    return bool(db.scalar(select(func.count(CentrePackage.id))))


def master_key(db: Session) -> bytes:
    """AES-256 key that wraps every package's data key. Created on first use."""
    path = Path(settings.package_key_file)
    if not path.exists():
        if _packages_exist(db):
            raise RuntimeError(f"The package master key is missing ({path}). Restore it from backup: "
                               "a new key could not unwrap existing packages.")
        ensure_creatable(path, "The package master key")
        create_once(path, AESGCM.generate_key(bit_length=256))
    return read_key(path, "Package master key")


def signing_key(db: Session) -> Ed25519PrivateKey:
    """The KAVACH distribution signing key. Created on first use."""
    path = Path(settings.distribution_key_file)
    if not path.exists():
        if _packages_exist(db):
            raise RuntimeError(f"The distribution signing key is missing ({path}). Restore it from backup: "
                               "a new key would not match existing package signatures.")
        ensure_creatable(path, "The distribution signing key")
        create_once(path, Ed25519PrivateKey.generate().private_bytes_raw())
    raw = read_key(path, "Distribution signing key")
    return Ed25519PrivateKey.from_private_bytes(raw)


def public_key_hex(db: Session) -> str:
    return signing_key(db).public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def key_id(public_hex: str) -> str:
    return sha256_hex(bytes.fromhex(public_hex))[:16]


# ---------- package contents ----------

def package_dir() -> Path:
    return Path(settings.package_dir)


def file_path(pkg: CentrePackage) -> Path:
    """Local path of a package file (local storage only; tests use it to inspect or tamper with files)."""
    return package_dir() / pkg.file_name


def read_file(pkg: CentrePackage) -> bytes | None:
    """The sealed package bytes from the configured storage, or None if missing or unreachable."""
    try:
        return storage.get("packages", pkg.file_name)
    except storage.StorageError:
        return None


def delete_file(file_name: str) -> None:
    try:
        storage.delete("packages", file_name)
    except storage.StorageError:
        pass  # a leftover superseded copy is never served (status check) — not worth failing the reissue


def variant_mapping(db: Session, paper: Paper, v: PaperVariant) -> dict:
    row = db.scalar(select(PaperDNA).where(PaperDNA.variant_id == v.id))
    if row is None:
        raise HTTPException(409, f"Variant {v.code} has no Paper DNA record.")
    try:
        return dna.decrypt_mapping(row.nonce, row.ciphertext, dna.associated_data(paper.code, v.code, v.centre.code))
    except Exception as exc:  # noqa: BLE001  (missing key, tampered or moved ciphertext)
        raise HTTPException(500, f"The Paper DNA for {v.code} could not be decrypted — the key is missing "
                                 "or the record was altered.") from exc


def variant_content(db: Session, exam: Exam, paper: Paper, v: PaperVariant) -> dict:
    """The centre's question paper in its own order. Deliberately excludes the answer key,
    explanations and master positions (the Paper DNA mapping stays secret)."""
    mapping = variant_mapping(db, paper, v)
    items = {it.position: it for it in paper.items}
    topics = {t.id: t.name for t in db.scalars(select(Topic))}
    sections: list[dict] = []
    current = None
    for n, (pos, perm) in enumerate(mapping["order"], start=1):
        it = items[pos]
        if it.topic_id != current:
            current = it.topic_id
            sections.append({"topic": topics.get(it.topic_id, ""), "questions": []})
        opts = it.snapshot["options"]
        sections[-1]["questions"].append({"number": n, "text": it.snapshot["text"],
                                          "options": [opts[k] for k in perm]})
    lines = [ln.strip() for ln in exam.instructions.splitlines() if ln.strip()] or pdf.DEFAULT_INSTRUCTIONS
    return {
        "type": CONTENT_TYPE, "v": 1,
        "exam": {"id": exam.id, "code": exam.code, "name": exam.name,
                 "date": signing.as_utc(exam.exam_date).isoformat(), "duration_minutes": exam.duration_minutes},
        "centre": {"code": v.centre.code, "name": v.centre.name},
        "paper_id": v.code, "instructions": lines, "sections": sections,
    }


def binding(pkg_code: str, exam: Exam, centre: Centre, paper: Paper, v: PaperVariant, rnd: ApprovalRound) -> str:
    """GCM associated data: the ciphertext only decrypts under exactly this binding."""
    return "|".join(["KAVACH-PKG", pkg_code, exam.code, centre.code, paper.code, v.code, rnd.code,
                     rnd.package_sha256])


# ---------- building ----------

def _code(v: PaperVariant, attempt: int) -> str:
    return f"PKG-{v.code}-A{attempt}"


def build_package(db: Session, exam: Exam, paper: Paper, rnd: ApprovalRound, v: PaperVariant, *,
                  attempt: int, actor: str) -> CentrePackage:
    centre = v.centre
    code = _code(v, attempt)
    plaintext = canonical_json(variant_content(db, exam, paper, v)).encode("utf-8")
    aad = binding(code, exam, centre, paper, v, rnd)

    data_key = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)
    blob = MAGIC + nonce + AESGCM(data_key).encrypt(nonce, plaintext, aad.encode("utf-8"))
    kek = master_key(db)
    wrap_nonce = os.urandom(12)
    wrapped = AESGCM(kek).encrypt(wrap_nonce, data_key, f"KAVACH-PKG-KEY|{code}".encode())

    signer = signing_key(db)
    pub = signer.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    created = now()
    manifest = {
        "type": MANIFEST_TYPE, "v": 1,
        "package": code, "attempt": attempt,
        "exam": {"id": exam.id, "code": exam.code, "name": exam.name},
        "centre": {"id": centre.id, "code": centre.code, "mode": centre.mode},
        "paper": {"code": paper.code, "variant": v.code, "sha256": paper.sha256},
        "approval": {"round": rnd.code, "package_sha256": rnd.package_sha256},
        "cipher": CIPHER, "layout": "KVPKG1|nonce(12)|ciphertext+tag", "binding": aad,
        "ciphertext_sha256": sha256_hex(blob), "content_sha256": sha256_hex(plaintext), "size": len(blob),
        "signing_key_id": key_id(pub), "created_at": created.isoformat(),
    }
    signature = signer.sign(canonical_json(manifest).encode("utf-8")).hex()

    rel = f"{exam.code}/{code}.kvpkg"
    storage.put("packages", rel, blob)

    pkg = CentrePackage(
        code=code, exam_id=exam.id, paper_id=paper.id, round_id=rnd.id, centre_id=centre.id, variant_id=v.id,
        mode=centre.mode, attempt=attempt, status="published" if centre.mode == "online" else "awaiting_transfer",
        file_name=rel, size_bytes=len(blob), ciphertext_sha256=manifest["ciphertext_sha256"],
        content_sha256=manifest["content_sha256"], package_sha256=rnd.package_sha256, manifest=manifest,
        signature=signature, signing_key_id=manifest["signing_key_id"], wrapped_key=wrapped, wrap_nonce=wrap_nonce,
        master_key_id=sha256_hex(kek)[:16], created_by=actor, created_at=created,
    )
    db.add(pkg)
    db.flush()
    add_event(db, pkg, kind="built", outcome="ok", actor=actor,
              detail={"attempt": attempt, "size": len(blob), "ciphertext_sha256": pkg.ciphertext_sha256})
    return pkg


def add_event(db: Session, pkg: CentrePackage, *, kind: str, outcome: str, actor: str = "",
              user: User | None = None, detail: dict | None = None, range_start: int | None = None,
              range_end: int | None = None, bytes_served: int | None = None) -> PackageEvent:
    ev = PackageEvent(package_id=pkg.id, centre_id=pkg.centre_id, user_id=user.id if user else None,
                      actor=actor, kind=kind, outcome=outcome, detail=detail, range_start=range_start,
                      range_end=range_end, bytes_served=bytes_served, created_at=now())
    db.add(ev)
    return ev


def active_packages(db: Session, paper: Paper) -> dict[int, CentrePackage]:
    rows = db.scalars(select(CentrePackage).where(CentrePackage.paper_id == paper.id,
                                                  CentrePackage.status != "superseded"))
    return {p.centre_id: p for p in rows}


def require_release(db: Session, exam: Exam) -> tuple[Paper, ApprovalRound]:
    """The distribution gate: an approved paper whose 3+ trustee signatures still verify."""
    paper = exam.paper
    if paper is None:
        raise HTTPException(409, "This exam has no paper yet.")
    if not appr.release_eligible(db, paper, exam):
        raise HTTPException(409, "This paper is not released: it needs 3 valid, signed trustee approvals of "
                                 "its current package hash before it can be distributed.")
    return paper, appr.latest_round(paper)


def distribute(db: Session, exam: Exam, centre_ids: list[int] | None, actor: str) -> tuple[list[CentrePackage], list[int]]:
    """Build packages for the target centres (default: every centre assigned to the exam).
    Centres that already have a live package are skipped. Returns (created, skipped centre ids)."""
    paper, rnd = require_release(db, exam)
    assigned = {c.id for c in exam.centres}
    targets = list(dict.fromkeys(centre_ids)) if centre_ids else sorted(assigned)
    if not targets:
        raise HTTPException(400, "Choose at least one centre.")
    outside = [i for i in targets if i not in assigned]
    if outside:
        raise HTTPException(400, f"{len(outside)} selected centre(s) are not assigned to this exam.")
    variants = {v.centre_id: v for v in paper.variants}
    existing = active_packages(db, paper)
    created, skipped = [], []
    for cid in targets:
        if cid in existing:
            skipped.append(cid)
            continue
        v = variants.get(cid)
        if v is None:
            raise HTTPException(409, "A centre has no Paper DNA variant — regenerate the paper's variants.")
        last = db.scalar(select(func.max(CentrePackage.attempt)).where(
            CentrePackage.paper_id == paper.id, CentrePackage.centre_id == cid)) or 0
        created.append(build_package(db, exam, paper, rnd, v, attempt=last + 1, actor=actor))
    return created, skipped


def retry(db: Session, exam: Exam, pkg: CentrePackage, actor: str, reason: str) -> CentrePackage:
    """Replace a package with a freshly built attempt (new data key, new file)."""
    if pkg.status == "superseded":
        raise HTTPException(409, "This package was already replaced.")
    if pkg.status == "verified":
        raise HTTPException(409, "This centre already verified its package; there is nothing to retry.")
    paper, rnd = require_release(db, exam)
    pkg.status, pkg.superseded_at = "superseded", now()
    add_event(db, pkg, kind="retry", outcome="ok", actor=actor, detail={"reason": reason})
    db.flush()  # free the "one live package" slot before inserting the new attempt
    return build_package(db, exam, paper, rnd, pkg.variant, attempt=pkg.attempt + 1, actor=actor)


# ---------- verification ----------

def _check(name: str, ok: bool, detail: str) -> dict:
    return {"name": name, "ok": bool(ok), "detail": detail}


def verify_package(db: Session, pkg: CentrePackage, exam: Exam, centre: Centre) -> list[dict]:
    """Every server-side check a package must pass before its centre is READY."""
    checks: list[dict] = []
    m = pkg.manifest or {}
    checks.append(_check("Current package", pkg.status != "superseded",
                         "Latest attempt for this centre" if pkg.status != "superseded" else "Replaced by a newer attempt"))

    blob = read_file(pkg)
    checks.append(_check("Package file present", blob is not None and len(blob) == pkg.size_bytes == m.get("size"),
                         f"{pkg.size_bytes:,} bytes" if blob is not None else "Missing on the server"))
    digest = sha256_hex(blob) if blob is not None else ""
    checks.append(_check("SHA-256 matches manifest", digest == pkg.ciphertext_sha256 == m.get("ciphertext_sha256"),
                         "Encrypted bytes hash to the signed value" if digest == pkg.ciphertext_sha256
                         else "Bytes differ from the signed manifest (corrupted or substituted)"))

    pub = public_key_hex(db)
    sig_ok = False
    try:
        signing_key(db).public_key().verify(bytes.fromhex(pkg.signature), canonical_json(m).encode("utf-8"))
        sig_ok = m.get("signing_key_id") == key_id(pub) == pkg.signing_key_id
    except (InvalidSignature, ValueError):
        sig_ok = False
    checks.append(_check("Ed25519 manifest signature", sig_ok,
                         f"Signed by distribution key {key_id(pub)}" if sig_ok else "Signature does not verify"))

    bound = (m.get("exam", {}).get("id") == exam.id == pkg.exam_id
             and m.get("exam", {}).get("code") == exam.code
             and m.get("centre", {}).get("id") == centre.id == pkg.centre_id
             and m.get("centre", {}).get("code") == centre.code
             and m.get("package") == pkg.code)
    checks.append(_check("Exam ID and centre ID", bound, f"{exam.code} · {centre.code}" if bound
                         else "Manifest is for a different exam, centre or package"))

    paper = exam.paper
    rnd = appr.latest_round(paper) if paper else None
    released = bool(paper and appr.release_eligible(db, paper, exam))
    approval_ok = (released and rnd is not None and rnd.id == pkg.round_id
                   and m.get("approval", {}).get("package_sha256") == rnd.package_sha256 == pkg.package_sha256
                   and m.get("paper", {}).get("sha256") == paper.sha256)
    checks.append(_check("3-of-5 trustee approval", approval_ok,
                         f"Round {rnd.code} still verifies" if approval_ok
                         else "The approving round no longer verifies or does not match this package"))

    decrypt_ok = False
    if blob is not None and blob.startswith(MAGIC):
        try:
            kek = master_key(db)
            data_key = AESGCM(kek).decrypt(pkg.wrap_nonce, pkg.wrapped_key, f"KAVACH-PKG-KEY|{pkg.code}".encode())
            n = len(MAGIC)
            plain = AESGCM(data_key).decrypt(blob[n:n + 12], blob[n + 12:], m.get("binding", "").encode("utf-8"))
            content = json.loads(plain)
            decrypt_ok = (sha256_hex(plain) == pkg.content_sha256
                          and content.get("paper_id") == pkg.variant.code
                          and content.get("centre", {}).get("code") == centre.code)
        except (InvalidTag, ValueError, KeyError):
            decrypt_ok = False
    checks.append(_check("Sealed content intact (AES-256-GCM)", decrypt_ok,
                         "Authenticated decryption on the server matches the content hash" if decrypt_ok
                         else "Authenticated decryption failed"))
    return checks


# ---------- views ----------

def counts(rows: list[CentrePackage | None], assigned_modes: list[str]) -> dict:
    """Distribution counters over the assigned centres (rows aligned with assigned_modes)."""
    c = {"assigned": len(assigned_modes), "online": assigned_modes.count("online"),
         "offline": assigned_modes.count("offline"), "packaged": 0, "pending": 0, "downloaded": 0,
         "verified": 0, "failed": 0, "awaiting_transfer": 0, "transferred": 0, "not_built": 0}
    for pkg, mode in zip(rows, assigned_modes):
        if pkg is None:
            c["not_built"] += 1
            continue
        c["packaged"] += 1
        s = pkg.status
        if mode == "offline" or pkg.mode == "offline":
            c["transferred" if s == "transferred" else "awaiting_transfer"] += 1
            continue
        if s == "verified":
            c["verified"] += 1
            c["downloaded"] += 1
        elif s == "failed":
            c["failed"] += 1
        elif s == "downloaded":
            c["downloaded"] += 1
        else:
            c["pending"] += 1
    return c
