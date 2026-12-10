"""Centre distribution API (Phase 7).

/api/distribution/*  — Exam Controller distributes, retries and records offline transfers
                       (distribution.manage); admin and auditor watch (distribution.read).
/api/centre/packages — a Centre Operator downloads and verifies ONLY their own centre's sealed
                       package (centre.packages). Another centre's package is answered with 404 and
                       the attempt is recorded. Nothing here returns a data key or an answer key.
"""

import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database import get_db, transaction
from models import Centre, CentrePackage, Exam, PackageEvent, User
from schemas.distribution import (CentrePackages, CentreRow, DistributeIn, DistributeResult, DistributionCounts,
                                  DistributionExam, DistributionKey, DistributionOverview, PackageEventOut,
                                  PackageOut, RetryIn, SignedManifest, TransferIn, VerifyIn, VerifyResult)
from services import airlock
from services import approvals as appr
from services import distribution as svc
from services.audit import log_event
from services.auth import actor_label, require
from utils.hashing import canonical_json

router = APIRouter(prefix="/api/distribution", tags=["distribution"])
centre_router = APIRouter(prefix="/api/centre", tags=["centre packages"])

can_read = require("distribution.read")
can_manage = require("distribution.manage")
can_download = require("centre.packages")
any_signed_in = require("distribution.read", "centre.packages", any_of=True)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _exam(db: Session, exam_id: int) -> Exam:
    exam = db.scalar(select(Exam).where(Exam.id == exam_id).execution_options(populate_existing=True))
    if exam is None:
        raise HTTPException(404, "Exam not found.")
    return exam


def _pkg_out(p: CentrePackage, exam: Exam) -> PackageOut:
    m = p.manifest or {}
    return PackageOut(
        id=p.id, code=p.code, attempt=p.attempt, status=p.status, mode=p.mode, exam_id=exam.id,
        exam_code=exam.code, exam_name=exam.name, exam_date=exam.exam_date,
        paper_code=m.get("paper", {}).get("code", ""), variant_code=m.get("paper", {}).get("variant", ""),
        round_code=m.get("approval", {}).get("round", ""), centre_code=m.get("centre", {}).get("code", ""),
        size_bytes=p.size_bytes, ciphertext_sha256=p.ciphertext_sha256, package_sha256=p.package_sha256,
        signing_key_id=p.signing_key_id, created_at=p.created_at, first_download_at=p.first_download_at,
        downloaded_at=p.downloaded_at, verified_at=p.verified_at, verified_by=p.verified_by, failed_at=p.failed_at,
        failure_reason=p.failure_reason, transferred_at=p.transferred_at, transfer_medium=p.transfer_medium,
        transfer_reference=p.transfer_reference, transferred_by=p.transferred_by, superseded_at=p.superseded_at,
    )


def _event_out(e: PackageEvent, codes: dict[int, str], centres: dict[int, str]) -> PackageEventOut:
    return PackageEventOut(id=e.id, package_code=codes.get(e.package_id, ""), centre_code=centres.get(e.centre_id, ""),
                           actor=e.actor, kind=e.kind, outcome=e.outcome, range_start=e.range_start,
                           range_end=e.range_end, bytes_served=e.bytes_served, detail=e.detail,
                           created_at=e.created_at)


def _events(db: Session, *conds, limit: int = 60) -> list[PackageEventOut]:
    rows = list(db.scalars(select(PackageEvent).where(*conds).order_by(PackageEvent.id.desc()).limit(limit)))
    pkg_ids = {e.package_id for e in rows}
    codes = dict(db.execute(select(CentrePackage.id, CentrePackage.code).where(CentrePackage.id.in_(pkg_ids))).all()) \
        if pkg_ids else {}
    centres = dict(db.execute(select(Centre.id, Centre.code).where(Centre.id.in_({e.centre_id for e in rows}))).all()) \
        if rows else {}
    return [_event_out(e, codes, centres) for e in rows]


def _summary(db: Session, exam: Exam) -> tuple[DistributionExam, dict[int, CentrePackage]]:
    paper = exam.paper
    rnd = appr.latest_round(paper) if paper else None
    live = svc.active_packages(db, paper) if paper else {}
    assigned = list(exam.centres)
    counts = svc.counts([live.get(c.id) for c in assigned], [c.mode for c in assigned])
    eligible = bool(paper and paper.status == "approved" and appr.release_eligible(db, paper, exam))
    return DistributionExam(
        exam_id=exam.id, exam_code=exam.code, exam_name=exam.name, exam_date=exam.exam_date,
        paper_code=paper.code if paper else None, paper_status=paper.status if paper else None,
        round_code=rnd.code if rnd else None, eligible=eligible, counts=DistributionCounts(**counts),
    ), live


# ---------------- Exam Controller / oversight ----------------

@router.get("/public-key", response_model=DistributionKey)
def distribution_key(db: Session = Depends(get_db), _user: User = Depends(any_signed_in)) -> DistributionKey:
    pub = svc.public_key_hex(db)
    return DistributionKey(public_key=pub, key_id=svc.key_id(pub))


@router.get("/exams", response_model=list[DistributionExam])
def distribution_exams(db: Session = Depends(get_db), _user: User = Depends(can_read)) -> list[DistributionExam]:
    """Exams whose paper reached trustee approval (approved first, then newest)."""
    exams = [e for e in db.scalars(select(Exam).order_by(Exam.exam_date.desc()))
             if e.paper and e.paper.status in ("pending_approval", "approved", "rejected")]
    out = [_summary(db, e)[0] for e in exams]
    return sorted(out, key=lambda x: not x.eligible)


@router.get("/exams/{exam_id}", response_model=DistributionOverview)
def distribution_overview(exam_id: int, db: Session = Depends(get_db),
                          _user: User = Depends(can_read)) -> DistributionOverview:
    exam = _exam(db, exam_id)
    summary, live = _summary(db, exam)
    assigned = {c.id for c in exam.centres}
    operators = dict(db.execute(select(User.centre_id, func.count(User.id))
                                .where(User.centre_id.is_not(None), User.is_active.is_(True))
                                .group_by(User.centre_id)).all())
    centres = list(db.scalars(select(Centre).order_by(Centre.mode.desc(), Centre.code)))
    rows = [CentreRow(id=c.id, code=c.code, name=c.name, city=c.city, state=c.state, region=c.region, mode=c.mode,
                      assigned=c.id in assigned, operators=operators.get(c.id, 0),
                      package=_pkg_out(live[c.id], exam) if c.id in live else None) for c in centres]
    pub = svc.public_key_hex(db)
    pkg_ids = select(CentrePackage.id).where(CentrePackage.exam_id == exam.id)
    return DistributionOverview(
        **summary.model_dump(), total_centres=len(centres),
        total_online=sum(1 for c in centres if c.mode == "online"),
        total_offline=sum(1 for c in centres if c.mode == "offline"),
        signing_key_id=svc.key_id(pub), centres=rows, events=_events(db, PackageEvent.package_id.in_(pkg_ids)),
    )


@router.post("/exams/{exam_id}/packages", response_model=DistributeResult)
def distribute(exam_id: int, data: DistributeIn, db: Session = Depends(get_db),
               user: User = Depends(can_manage)) -> DistributeResult:
    exam = _exam(db, exam_id)
    actor = actor_label(user)
    with transaction(db):
        created, skipped = svc.distribute(db, exam, data.centre_ids, actor)
        online = sum(1 for p in created if p.mode == "online")
        offline = len(created) - online
        if created:
            log_event(db, category="distribution", action="Centre packages built", actor=actor, target=exam.code,
                      details={"paper": exam.paper.code, "round": appr.latest_round(exam.paper).code,
                               "created": len(created), "online": online, "offline": offline,
                               "skipped": len(skipped), "cipher": svc.CIPHER, "signature": svc.SIGNATURE},
                      commit=False)
    msg = (f"Built {len(created)} sealed package(s): {online} published for online download, "
           f"{offline} awaiting offline transfer.") if created else "Every selected centre already has a package."
    if skipped and created:
        msg += f" {len(skipped)} centre(s) already had one."
    return DistributeResult(created=len(created), skipped=len(skipped), online=online, offline=offline, message=msg)


def _package(db: Session, package_id: int) -> tuple[CentrePackage, Exam]:
    pkg = db.get(CentrePackage, package_id)
    if pkg is None:
        raise HTTPException(404, "Package not found.")
    return pkg, _exam(db, pkg.exam_id)


@router.post("/packages/{package_id}/retry", response_model=PackageOut)
def retry_package(package_id: int, data: RetryIn, db: Session = Depends(get_db),
                  user: User = Depends(can_manage)) -> PackageOut:
    pkg, exam = _package(db, package_id)
    old_file, previous = svc.file_path(pkg), pkg.status
    actor = actor_label(user)
    with transaction(db):
        new = svc.retry(db, exam, pkg, actor, data.reason.strip())
        revoked = airlock.revoke_for_package(db, pkg, actor, f"Package {pkg.code} reissued as {new.code}")
        if revoked is not None:
            log_event(db, category="security", action="AIRLOCK capsule revoked", actor=actor, target=revoked.code,
                      severity="critical", details={"centre": pkg.centre.code, "reason": "package reissued"},
                      commit=False)
        log_event(db, category="distribution", action="Centre package reissued", actor=actor, target=new.code,
                  severity="warning", details={"replaces": pkg.code, "centre": pkg.centre.code,
                                               "previous_status": previous, "reason": data.reason.strip()},
                  commit=False)
    old_file.unlink(missing_ok=True)  # the replaced sealed copy is no longer served
    return _pkg_out(new, exam)


@router.post("/packages/{package_id}/transfer", response_model=PackageOut)
def record_transfer(package_id: int, data: TransferIn, db: Session = Depends(get_db),
                    user: User = Depends(can_manage)) -> PackageOut:
    """Offline centres: record the physical hand-over. Only then is the centre counted as delivered."""
    pkg, exam = _package(db, package_id)
    if pkg.mode != "offline":
        raise HTTPException(409, "Online centres receive their package through the centre portal.")
    if pkg.status != "awaiting_transfer":
        raise HTTPException(409, f"This package is {pkg.status.replace('_', ' ')}; only a package awaiting "
                                 "transfer can be recorded.")
    actor = actor_label(user)
    with transaction(db):
        pkg.status, pkg.transferred_at = "transferred", svc.now()
        pkg.transfer_medium, pkg.transfer_reference, pkg.transferred_by = data.medium, data.reference.strip(), actor
        svc.add_event(db, pkg, kind="transfer", outcome="ok", actor=actor, user=user,
                      detail={"medium": data.medium, "reference": data.reference.strip()})
        log_event(db, category="distribution", action="Offline package transfer recorded", actor=actor,
                  target=pkg.code, details={"centre": pkg.centre.code, "medium": data.medium,
                                            "reference": data.reference.strip(),
                                            "ciphertext_sha256": pkg.ciphertext_sha256}, commit=False)
    return _pkg_out(pkg, exam)


@router.get("/packages/{package_id}/file")
def controller_file(package_id: int, db: Session = Depends(get_db), user: User = Depends(can_manage)) -> Response:
    """The sealed file of an OFFLINE package, for physical transfer. Still encrypted; no key included."""
    pkg, _exam_row = _package(db, package_id)
    if pkg.mode != "offline" or pkg.status == "superseded":
        raise HTTPException(409, "Only a current offline package can be exported for physical transfer.")
    path = svc.file_path(pkg)
    if not path.exists():
        raise HTTPException(503, "The package file is missing on the server — reissue the package.")
    with transaction(db):
        svc.add_event(db, pkg, kind="export", outcome="ok", actor=actor_label(user), user=user)
        log_event(db, category="distribution", action="Offline package exported", actor=actor_label(user),
                  target=pkg.code, details={"centre": pkg.centre.code}, commit=False)
    return Response(path.read_bytes(), media_type="application/octet-stream", headers={
        "Content-Disposition": f'attachment; filename="{pkg.code}.kvpkg"', "Cache-Control": "no-store"})


# ---------------- Centre Operator ----------------

def _own_centre(user: User) -> Centre:
    if user.centre is None:
        raise HTTPException(403, "This account is not linked to an examination centre.")
    return user.centre


def _own_package(db: Session, user: User, package_id: int, action: str) -> tuple[CentrePackage, Exam, Centre]:
    """The package, only if it belongs to the operator's centre. Anything else is 404 (so other
    centres' package IDs can't be probed) and the refused attempt is recorded."""
    centre = _own_centre(user)
    pkg = db.get(CentrePackage, package_id)
    if pkg is None or pkg.centre_id != centre.id:
        if pkg is not None:
            with transaction(db):
                svc.add_event(db, pkg, kind="denied", outcome="refused", actor=actor_label(user), user=user,
                              detail={"action": action, "operator_centre": centre.code})
                log_event(db, category="security", action="Package access refused: wrong centre",
                          actor=actor_label(user), target=pkg.code, severity="critical",
                          details={"operator_centre": centre.code, "package_centre": pkg.centre.code, "action": action},
                          commit=False)
        raise HTTPException(404, "Package not found.")
    return pkg, _exam(db, pkg.exam_id), centre


@centre_router.get("/packages", response_model=CentrePackages)
def my_packages(db: Session = Depends(get_db), user: User = Depends(can_download)) -> CentrePackages:
    centre = _own_centre(user)
    pkgs = list(db.scalars(select(CentrePackage).where(CentrePackage.centre_id == centre.id)
                           .order_by(CentrePackage.created_at.desc(), CentrePackage.id.desc())))
    exams = {e.id: e for e in db.scalars(select(Exam).where(Exam.id.in_({p.exam_id for p in pkgs})))} if pkgs else {}
    live = [p for p in pkgs if p.status != "superseded"]
    ready = bool(live) and all(p.status == "verified" for p in live if p.mode == "online") and any(
        p.status == "verified" for p in live)
    return CentrePackages(centre_code=centre.code, centre_mode=centre.mode, ready=ready,
                          packages=[_pkg_out(p, exams[p.exam_id]) for p in pkgs],
                          events=_events(db, PackageEvent.centre_id == centre.id, limit=40))


@centre_router.get("/packages/{package_id}/manifest", response_model=SignedManifest)
def package_manifest(package_id: int, db: Session = Depends(get_db),
                     user: User = Depends(can_download)) -> SignedManifest:
    pkg, _exam_row, _centre = _own_package(db, user, package_id, "manifest")
    pub = svc.public_key_hex(db)
    return SignedManifest(package_id=pkg.id, manifest_json=canonical_json(pkg.manifest), signature=pkg.signature,
                          public_key=pub, signing_key_id=svc.key_id(pub))


_RANGE = re.compile(r"^bytes=(\d+)-(\d*)$")


@centre_router.get("/packages/{package_id}/file")
def download_package(package_id: int, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(can_download)) -> Response:
    """The sealed (encrypted) package. Supports Range requests so an interrupted download resumes;
    If-Range with the ETag (the ciphertext SHA-256) makes sure a resumed download is the same file."""
    pkg, _exam_row, centre = _own_package(db, user, package_id, "download")
    actor = actor_label(user)
    if pkg.status == "superseded":
        raise HTTPException(410, "This package was replaced by a newer one. Refresh to get the current package.")
    if pkg.mode != "online":
        raise HTTPException(409, "Offline centres receive their package by recorded physical transfer.")
    path = svc.file_path(pkg)
    if not path.exists():
        with transaction(db):
            svc.add_event(db, pkg, kind="download", outcome="failed", actor=actor, user=user,
                          detail={"error": "file missing on server"})
        raise HTTPException(503, "The package file is unavailable. The Exam Controller has been shown the failure.")
    blob = path.read_bytes()
    size = len(blob)
    etag = f'"{pkg.ciphertext_sha256}"'
    start, end, status_code = 0, size - 1, 200
    rng = request.headers.get("range")
    if_range = request.headers.get("if-range")
    if rng and (if_range is None or if_range == etag):
        m = _RANGE.match(rng.strip())
        if not m or int(m.group(1)) >= size:
            raise HTTPException(416, "Requested range is not satisfiable.", headers={"Content-Range": f"bytes */{size}"})
        start = int(m.group(1))
        end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
        if end < start:
            raise HTTPException(416, "Requested range is not satisfiable.", headers={"Content-Range": f"bytes */{size}"})
        status_code = 206
    complete = end == size - 1
    with transaction(db):
        when = svc.now()
        if pkg.first_download_at is None:
            pkg.first_download_at = when
        if pkg.status in ("published", "failed"):
            pkg.status = "downloading"
        if complete and pkg.status == "downloading":
            pkg.status = "downloaded"
        if complete and pkg.downloaded_at is None:
            pkg.downloaded_at = when
        svc.add_event(db, pkg, kind="download", outcome="ok" if complete else "partial", actor=actor, user=user,
                      range_start=start, range_end=end, bytes_served=end - start + 1,
                      detail={"resumed": start > 0, "of": size})
        if start == 0:
            log_event(db, category="distribution", action="Package download started", actor=actor, target=pkg.code,
                      details={"centre": centre.code, "size": size}, commit=False)
        if complete:
            log_event(db, category="distribution", action="Package download completed", actor=actor, target=pkg.code,
                      details={"centre": centre.code, "resumed_from": start}, commit=False)
    headers = {"Accept-Ranges": "bytes", "ETag": etag, "Cache-Control": "no-store",
               "Content-Disposition": f'attachment; filename="{pkg.code}.kvpkg"'}
    if status_code == 206:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    return Response(blob[start:end + 1], status_code=status_code, media_type="application/octet-stream",
                    headers=headers)


@centre_router.post("/packages/{package_id}/verify", response_model=VerifyResult)
def verify_package(package_id: int, data: VerifyIn, db: Session = Depends(get_db),
                   user: User = Depends(can_download)) -> VerifyResult:
    """The centre reports what it downloaded; the backend repeats every check. READY only if all pass."""
    pkg, exam, centre = _own_package(db, user, package_id, "verify")
    actor = actor_label(user)
    if pkg.status == "superseded":
        raise HTTPException(410, "This package was replaced by a newer one.")
    if pkg.mode != "online":
        raise HTTPException(409, "Offline packages are verified at the centre when they are opened.")
    if pkg.downloaded_at is None:
        raise HTTPException(409, "Download the complete package before verifying it.")
    checks = [
        {"name": "Downloaded bytes match", "ok": data.ciphertext_sha256 == pkg.ciphertext_sha256
         and data.size == pkg.size_bytes,
         "detail": "Your copy hashes to the signed SHA-256" if data.ciphertext_sha256 == pkg.ciphertext_sha256
         else "Your copy differs from the signed package — download it again"},
        {"name": "Signature checked in this browser", "ok": data.client_signature != "invalid",
         "detail": {"valid": "Ed25519 signature valid", "unsupported": "This browser can't check Ed25519; "
                    "the server check below applies", "invalid": "The signature did not verify in this browser"}[
             data.client_signature]},
        *svc.verify_package(db, pkg, exam, centre),
    ]
    ok = all(c["ok"] for c in checks)
    with transaction(db):
        when = svc.now()
        if ok:
            pkg.status, pkg.verified_at, pkg.verified_by, pkg.failure_reason = "verified", when, actor, ""
        else:
            pkg.status, pkg.failed_at = "failed", when
            pkg.failure_reason = "; ".join(c["name"] for c in checks if not c["ok"])
        svc.add_event(db, pkg, kind="verify", outcome="ok" if ok else "failed", actor=actor, user=user,
                      detail={"client_sha256": data.ciphertext_sha256, "client_signature": data.client_signature,
                              "failed": [c["name"] for c in checks if not c["ok"]]})
        log_event(db, category="distribution" if ok else "security",
                  action="Centre package verified — centre READY" if ok else "Centre package verification failed",
                  actor=actor, target=pkg.code, severity="info" if ok else "critical",
                  details={"centre": centre.code, "exam": exam.code, "checks": {c["name"]: c["ok"] for c in checks}},
                  commit=False)
    return VerifyResult(ok=ok, status=pkg.status, ready=ok, checks=checks, package=_pkg_out(pkg, exam))
