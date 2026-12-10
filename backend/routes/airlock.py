"""KAVACH AIRLOCK API (Phase 8).

/api/airlock/centre/*  — an offline centre's operators (airlock.custody): register the vault, enrol as
                         custodian A or B, fetch the sealed package and the authorization capsule as two
                         separate downloads, and synchronise the vault's signed audit events.
/api/airlock/*         — the Exam Controller issues and revokes capsules and exports them for authorised
                         file transfer (distribution.manage); admin and auditor watch (distribution.read).

Release itself happens in the vault, offline, and needs both custodians; there is no server endpoint
that releases a paper and no manual override code.
"""

import json

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database import get_db, transaction
from models import AirlockEvent, AuthorizationCapsule, Centre, CentrePackage, Exam, Trustee, User, VaultDevice
from schemas.airlock import (AirlockCentreRow, AirlockCounts, AirlockEventOut, AirlockExam, AirlockOverview,
                             AirlockState, CapsuleDoc, CapsuleSummary, CentrePackageRef, CustodianIn, CustodianOut,
                             DeviceIn, DeviceOut, IssueIn, IssueResult, IssueSkip, RevocationDoc, RevokeIn,
                             SignedTime, SyncIn, SyncResult, TrustBundle, TrusteeAnchor)
from services import airlock as svc
from services import approvals as appr
from services import distribution as dist
from services import signing
from services.audit import log_event
from services.auth import actor_label, require

router = APIRouter(prefix="/api/airlock", tags=["airlock"])

can_custody = require("airlock.custody")
can_read = require("distribution.read")
can_manage = require("distribution.manage")


# ---------------- shared helpers ----------------

def _trust(db: Session, centre: Centre) -> TrustBundle:
    pub = dist.public_key_hex(db)
    trustees = [TrusteeAnchor(code=t.code, name=t.name, public_key=t.public_key, key_id=signing.key_id(t.public_key))
                for t in db.scalars(select(Trustee).order_by(Trustee.code)) if t.public_key]
    text, sig = svc.sign_doc(db, {"type": svc.TRUSTEES_TYPE, "v": 1, "at": svc.iso(svc.now()),
                                  "trustees": [t.model_dump() for t in trustees]})
    return TrustBundle(distribution_public_key=pub, signing_key_id=dist.key_id(pub), trustees=trustees,
                       trustees_json=text, trustees_signature=sig, time=SignedTime(**svc.signed_time(db, centre)))


def _device_out(d: VaultDevice | None) -> DeviceOut | None:
    if d is None:
        return None
    return DeviceOut(key_id=d.key_id, public_key=d.public_key, registered_by=d.registered_by,
                     registered_at=d.registered_at, last_seq=d.last_seq, last_hash=d.last_hash,
                     last_sync_at=d.last_sync_at)


def _custodian_out(k) -> CustodianOut:
    return CustodianOut(slot=k.slot, username=k.user.username, name=k.user.full_name, key_id=k.key_id,
                        public_key=k.public_key, device_key_id=k.device_key_id, created_at=k.created_at)


def _cap_summary(c: AuthorizationCapsule | None) -> CapsuleSummary | None:
    if c is None:
        return None
    m = c.manifest
    return CapsuleSummary(
        id=c.id, code=c.code, status=c.status, exam_code=m["exam"]["code"], package_code=m["package"]["code"],
        round_code=m["approval"]["round"], not_before=c.not_before, not_after=c.not_after, issued_by=c.issued_by,
        issued_at=c.issued_at, revoked_at=c.revoked_at, revoked_by=c.revoked_by, revoke_reason=c.revoke_reason,
        provisioned_at=c.provisioned_at, released_at=c.released_at, released_by=c.released_by,
        release_flag=c.release_flag)


def _current_package(db: Session, centre_id: int) -> CentrePackage | None:
    return db.scalar(select(CentrePackage).where(CentrePackage.centre_id == centre_id,
                                                 CentrePackage.status != "superseded")
                     .order_by(CentrePackage.created_at.desc(), CentrePackage.id.desc()).limit(1))


def _latest_capsule(db: Session, centre_id: int) -> AuthorizationCapsule | None:
    return db.scalar(select(AuthorizationCapsule).where(AuthorizationCapsule.centre_id == centre_id)
                     .order_by(AuthorizationCapsule.id.desc()).limit(1))


def _refuse_other_centre(db: Session, user: User, what: str, target: str, other_centre: str) -> None:
    with transaction(db):
        log_event(db, category="security", action="AIRLOCK access refused: wrong centre", actor=actor_label(user),
                  target=target, severity="critical",
                  details={"operator_centre": user.centre.code if user.centre else None,
                           "requested_centre": other_centre, "what": what}, commit=False)
    raise HTTPException(404, "Not found.")


# ---------------- centre (vault) ----------------

@router.get("/centre/state", response_model=AirlockState)
def centre_state(db: Session = Depends(get_db), user: User = Depends(can_custody)) -> AirlockState:
    centre = svc.offline_centre(user)
    keys = svc.custodians(db, centre.id)
    pkg = _current_package(db, centre.id)
    active = svc.active_capsule(db, centre.id)
    with transaction(db):  # the trust bundle may create the distribution key on first use
        trust = _trust(db, centre)
    return AirlockState(
        centre_id=centre.id, centre_code=centre.code, centre_name=centre.name, centre_city=centre.city,
        me=user.username, my_slot=next((k.slot for k in keys if k.user_id == user.id), None),
        device=_device_out(svc.active_device(db, centre.id)), custodians=[_custodian_out(k) for k in keys],
        package=CentrePackageRef(id=pkg.id, code=pkg.code, exam_code=pkg.manifest["exam"]["code"],
                                 exam_name=pkg.manifest["exam"]["name"], status=pkg.status,
                                 size_bytes=pkg.size_bytes, ciphertext_sha256=pkg.ciphertext_sha256) if pkg else None,
        capsule=CapsuleDoc(**svc.capsule_doc(active)) if active else None,
        capsule_summary=_cap_summary(active or _latest_capsule(db, centre.id)),
        revocations=[RevocationDoc(**r) for r in svc.revocation_docs(db, centre.id)], trust=trust)


@router.post("/centre/device", response_model=DeviceOut)
def register_device(data: DeviceIn, db: Session = Depends(get_db), user: User = Depends(can_custody)) -> DeviceOut:
    """Bind this centre's AIRLOCK vault (its Ed25519 public key). A new device replaces the old one and
    makes its custodian enrolments void, so a capsule must be re-issued."""
    actor = actor_label(user)
    with transaction(db):
        dev, replaced = svc.register_device(db, user, data.public_key)
        if replaced is not None:
            for k in svc.custodians(db, dev.centre_id):
                k.revoked_at = svc.now()
            cap = svc.active_capsule(db, dev.centre_id)
            if cap is not None:
                svc.revoke(db, cap, actor, "AIRLOCK vault device replaced")
        log_event(db, category="security", action="AIRLOCK vault registered", actor=actor, target=dev.centre.code,
                  severity="warning" if replaced else "info",
                  details={"device_key_id": dev.key_id, "replaces": replaced.key_id if replaced else None},
                  commit=False)
    return _device_out(dev)


@router.post("/centre/custodians", response_model=CustodianOut)
def enrol_custodian(data: CustodianIn, db: Session = Depends(get_db),
                    user: User = Depends(can_custody)) -> CustodianOut:
    """The signed-in operator becomes custodian A or B. Only the public key is sent; the private key
    stays in the vault, encrypted under the custodian's passphrase."""
    actor = actor_label(user)
    with transaction(db):
        key = svc.enrol_custodian(db, user, data.public_key, data.device_key_id)
        log_event(db, category="security", action="AIRLOCK custodian enrolled", actor=actor,
                  target=user.centre.code, details={"slot": key.slot, "custodian_key_id": key.key_id,
                                                    "device_key_id": key.device_key_id}, commit=False)
    return _custodian_out(key)


@router.get("/centre/capsule", response_model=CapsuleDoc)
def centre_capsule(db: Session = Depends(get_db), user: User = Depends(can_custody)) -> CapsuleDoc:
    """Channel 2 (online): the signed authorization capsule. It holds no usable key on its own."""
    centre = svc.offline_centre(user)
    cap = svc.active_capsule(db, centre.id)
    if cap is None:
        raise HTTPException(404, "No active authorization capsule for this centre yet.")
    with transaction(db):
        log_event(db, category="distribution", action="AIRLOCK capsule downloaded", actor=actor_label(user),
                  target=cap.code, details={"centre": centre.code}, commit=False)
    return CapsuleDoc(**svc.capsule_doc(cap))


@router.get("/centre/packages/{package_id}/file")
def centre_package_file(package_id: int, db: Session = Depends(get_db), user: User = Depends(can_custody)) -> Response:
    """Channel 1 (online, in advance): the sealed package of this offline centre. Still encrypted."""
    centre = svc.offline_centre(user)
    pkg = db.get(CentrePackage, package_id)
    if pkg is None:
        raise HTTPException(404, "Not found.")
    if pkg.centre_id != centre.id:
        with transaction(db):
            dist.add_event(db, pkg, kind="denied", outcome="refused", actor=actor_label(user), user=user,
                           detail={"action": "airlock download", "operator_centre": centre.code})
        _refuse_other_centre(db, user, "package", pkg.code, pkg.centre.code)
    if pkg.status == "superseded":
        raise HTTPException(410, "This package was replaced. Refresh the vault.")
    path = dist.file_path(pkg)
    if not path.exists():
        raise HTTPException(503, "The package file is unavailable on the server.")
    with transaction(db):
        dist.add_event(db, pkg, kind="download", outcome="ok", actor=actor_label(user), user=user,
                       bytes_served=pkg.size_bytes, detail={"channel": "airlock advance download"})
        log_event(db, category="distribution", action="AIRLOCK package downloaded in advance", actor=actor_label(user),
                  target=pkg.code, details={"centre": centre.code}, commit=False)
    return Response(path.read_bytes(), media_type="application/octet-stream", headers={
        "Content-Disposition": f'attachment; filename="{pkg.code}.kvpkg"', "Cache-Control": "no-store"})


@router.post("/centre/sync", response_model=SyncResult)
def sync(data: SyncIn, db: Session = Depends(get_db), user: User = Depends(can_custody)) -> SyncResult:
    """Accept the vault's signed, hash-chained audit events after reconnection. Events already received
    are reported as duplicates and never stored twice. Returns revocation notices and a signed time."""
    centre = svc.offline_centre(user)
    dev = db.scalar(select(VaultDevice).where(VaultDevice.key_id == data.device_key_id))
    if dev is None or dev.centre_id != centre.id:
        if dev is not None:
            _refuse_other_centre(db, user, "sync", dev.key_id, dev.centre.code)
        raise HTTPException(404, "This vault device is not registered for your centre.")
    actor = actor_label(user)
    with transaction(db):
        result = svc.ingest(db, dev, user, [e.model_dump() for e in data.events])
        for body, h in result["effects"]:
            effect = svc.apply_effect(db, dev, body, h)
            if effect:
                category, action, severity = effect
                log_event(db, category=category, action=action, actor=f"AIRLOCK {centre.code} via {actor}",
                          target=(body.get("data") or {}).get("capsule") or centre.code, severity=severity,
                          details={"event": body.get("id"), "seq": body.get("seq"), "kind": body.get("kind"),
                                   "device_time": body.get("at"), "event_hash": h,
                                   "data": body.get("data")}, commit=False)
        if result["rejected"]:
            log_event(db, category="security", action="AIRLOCK sync rejected events", actor=actor, target=centre.code,
                      severity="critical", details={"rejected": result["rejected"]}, commit=False)
        if result["accepted"] or result["duplicates"]:
            log_event(db, category="distribution", action="AIRLOCK audit synchronised", actor=actor,
                      target=centre.code, details={"accepted": len(result["accepted"]),
                                                   "duplicates": len(result["duplicates"]),
                                                   "server_seq": dev.last_seq}, commit=False)
        time = svc.signed_time(db, centre)
    return SyncResult(accepted=result["accepted"], duplicates=result["duplicates"], rejected=result["rejected"],
                      server_seq=dev.last_seq, server_hash=dev.last_hash,
                      revocations=[RevocationDoc(**r) for r in svc.revocation_docs(db, centre.id)],
                      time=SignedTime(**time))


# ---------------- controller / oversight ----------------

def _exam_row(db: Session, exam: Exam) -> AirlockExam:
    paper = exam.paper
    return AirlockExam(id=exam.id, code=exam.code, name=exam.name, exam_date=exam.exam_date,
                       released=bool(paper and paper.status == "approved" and appr.release_eligible(db, paper, exam)))


def _readiness(pkg, dev, n_keys, cap) -> str:
    if cap is not None and cap.release_flag:
        return "flagged"
    if cap is not None and cap.status == "active":
        return "released" if cap.released_at else "provisioned" if cap.provisioned_at else "issued"
    if pkg is None:
        return "no_package"
    if dev is None:
        return "needs_device"
    if n_keys < 2:
        return "needs_custodians"
    if cap is not None and cap.status == "revoked" and cap.package_id == pkg.id:
        return "revoked"
    return "ready_to_issue"


@router.get("/overview", response_model=AirlockOverview)
def overview(exam_id: int | None = None, db: Session = Depends(get_db),
             _user: User = Depends(can_read)) -> AirlockOverview:
    """All offline centres for one exam: package, vault, custodians, capsule, provisioning and release."""
    exams = [e for e in db.scalars(select(Exam).order_by(Exam.exam_date.desc()))
             if e.paper and e.paper.status in ("pending_approval", "approved", "rejected")]
    rows_exam = sorted((_exam_row(db, e) for e in exams), key=lambda x: not x.released)
    exam = next((e for e in exams if e.id == exam_id), None) if exam_id else \
        next((e for e in exams if e.id == rows_exam[0].id), None) if rows_exam else None
    centres = sorted((c for c in exam.centres if c.mode == "offline"), key=lambda c: c.code) if exam else []
    ids = [c.id for c in centres]
    pkgs = {p.centre_id: p for p in db.scalars(select(CentrePackage).where(
        CentrePackage.exam_id == exam.id, CentrePackage.status != "superseded"))} if exam else {}
    devices = {d.centre_id: d for d in db.scalars(select(VaultDevice).where(VaultDevice.centre_id.in_(ids),
                                                                         VaultDevice.revoked_at.is_(None)))}
    caps: dict[int, AuthorizationCapsule] = {}
    if exam:
        for c in db.scalars(select(AuthorizationCapsule).where(AuthorizationCapsule.exam_id == exam.id)
                            .order_by(AuthorizationCapsule.id)):
            if c.centre_id not in caps or c.status == "active" or caps[c.centre_id].status != "active":
                caps[c.centre_id] = c
    events = dict(db.execute(select(AirlockEvent.centre_id, func.count()).where(AirlockEvent.centre_id.in_(ids))
                             .group_by(AirlockEvent.centre_id)).all())
    operators = dict(db.execute(select(User.centre_id, func.count()).where(User.centre_id.in_(ids),
                                                                          User.is_active.is_(True))
                                .group_by(User.centre_id)).all())
    rows = []
    for c in centres:
        keys = svc.custodians(db, c.id)
        pkg, dev, cap = pkgs.get(c.id), devices.get(c.id), caps.get(c.id)
        rows.append(AirlockCentreRow(
            centre_id=c.id, centre_code=c.code, centre_name=c.name, city=c.city, operators=operators.get(c.id, 0),
            device_key_id=dev.key_id if dev else None, custodians=[f"{k.slot} · {k.user.username}" for k in keys],
            package_id=pkg.id if pkg else None, package_code=pkg.code if pkg else None,
            package_status=pkg.status if pkg else None, capsule=_cap_summary(cap),
            last_sync_at=dev.last_sync_at if dev else None, synced_events=events.get(c.id, 0),
            readiness=_readiness(pkg, dev, len(keys), cap)))
    counts = AirlockCounts(
        centres=len(rows), with_package=sum(r.package_id is not None for r in rows),
        devices=sum(r.device_key_id is not None for r in rows),
        custodians_complete=sum(len(r.custodians) == 2 for r in rows),
        capsules_active=sum(bool(r.capsule and r.capsule.status == "active") for r in rows),
        provisioned=sum(bool(r.capsule and r.capsule.status == "active" and r.capsule.provisioned_at) for r in rows),
        released=sum(bool(r.capsule and r.capsule.released_at) for r in rows),
        revoked=sum(bool(r.capsule and r.capsule.status == "revoked") for r in rows),
        flagged=sum(r.readiness == "flagged" for r in rows))
    window = svc.release_window(exam) if exam else (None, None)
    return AirlockOverview(exam=_exam_row(db, exam) if exam else None, exams=rows_exam, counts=counts,
                           centres=rows, not_before=window[0], not_after=window[1])


@router.post("/exams/{exam_id}/capsules", response_model=IssueResult)
def issue(exam_id: int, data: IssueIn, db: Session = Depends(get_db), user: User = Depends(can_manage)) -> IssueResult:
    """Issue a capsule to every offline centre (or the given ones) that has a current package, a
    registered vault and two custodians. Refused outright unless the 3-of-5 approval still verifies."""
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(404, "Exam not found.")
    paper, _rnd = dist.require_release(db, exam)
    actor = actor_label(user)
    offline = {c.id: c for c in exam.centres if c.mode == "offline"}
    if data.centre_ids is not None:
        unknown = set(data.centre_ids) - set(offline)
        if unknown:
            raise HTTPException(400, "Some centres are not offline centres of this exam.")
    targets = [offline[i] for i in (data.centre_ids if data.centre_ids is not None else sorted(offline))]
    pkgs = dist.active_packages(db, paper)
    issued, skipped = [], []
    with transaction(db):
        for c in targets:
            pkg = pkgs.get(c.id)
            if pkg is None:
                skipped.append(IssueSkip(centre_code=c.code, reason="No package distributed yet"))
                continue
            if svc.active_capsule(db, c.id):
                skipped.append(IssueSkip(centre_code=c.code, reason="Already has an active capsule"))
                continue
            if svc.active_device(db, c.id) is None:
                skipped.append(IssueSkip(centre_code=c.code, reason="AIRLOCK vault not registered"))
                continue
            if len(svc.custodians(db, c.id)) < 2:
                skipped.append(IssueSkip(centre_code=c.code, reason="Needs two enrolled custodians"))
                continue
            issued.append(svc.issue_capsule(db, exam, pkg, actor))
        if issued:
            log_event(db, category="distribution", action="AIRLOCK capsules issued", actor=actor, target=exam.code,
                      severity="warning", details={"capsules": [c.code for c in issued][:100], "count": len(issued),
                                                   "skipped": len(skipped)}, commit=False)
    return IssueResult(issued=[_cap_summary(c) for c in issued], skipped=skipped)


def _capsule(db: Session, capsule_id: int) -> AuthorizationCapsule:
    cap = db.get(AuthorizationCapsule, capsule_id)
    if cap is None:
        raise HTTPException(404, "Capsule not found.")
    return cap


@router.post("/capsules/{capsule_id}/revoke", response_model=CapsuleSummary)
def revoke(capsule_id: int, data: RevokeIn, db: Session = Depends(get_db),
           user: User = Depends(can_manage)) -> CapsuleSummary:
    """Emergency revocation. A signed notice is created; a disconnected centre only learns of it at its
    next synchronisation or authorised file transfer."""
    cap = _capsule(db, capsule_id)
    actor = actor_label(user)
    with transaction(db):
        svc.revoke(db, cap, actor, data.reason.strip())
        log_event(db, category="security", action="AIRLOCK capsule revoked", actor=actor, target=cap.code,
                  severity="critical", details={"centre": cap.manifest["centre"]["code"], "reason": data.reason.strip(),
                                                "already_provisioned": bool(cap.provisioned_at)}, commit=False)
    return _cap_summary(cap)


@router.get("/capsules/{capsule_id}/file")
def capsule_file(capsule_id: int, db: Session = Depends(get_db), user: User = Depends(can_manage)) -> Response:
    """Channel 2 by authorised file transfer: the signed capsule as a .kvtac file (no usable key inside)."""
    cap = _capsule(db, capsule_id)
    if cap.status != "active":
        raise HTTPException(409, "Only an active capsule can be exported.")
    with transaction(db):
        log_event(db, category="distribution", action="AIRLOCK capsule exported", actor=actor_label(user),
                  target=cap.code, details={"centre": cap.manifest["centre"]["code"]}, commit=False)
    body = json.dumps({"format": "KAVACH-TAC-FILE", "v": 1, **svc.capsule_doc(cap),
                       "revocations": svc.revocation_docs(db, cap.centre_id)}, indent=1)
    return Response(body, media_type="application/json", headers={
        "Content-Disposition": f'attachment; filename="{cap.code}.kvtac"', "Cache-Control": "no-store"})


@router.get("/centres/{centre_id}/revocations")
def revocations_file(centre_id: int, db: Session = Depends(get_db), user: User = Depends(can_manage)) -> Response:
    """Signed revocation notices for one centre, as a file to carry to a disconnected centre."""
    centre = db.get(Centre, centre_id)
    if centre is None:
        raise HTTPException(404, "Centre not found.")
    body = json.dumps({"format": "KAVACH-REVOCATIONS", "v": 1, "centre": centre.code,
                       "revocations": svc.revocation_docs(db, centre.id)}, indent=1)
    return Response(body, media_type="application/json", headers={
        "Content-Disposition": f'attachment; filename="revocations-{centre.code}.json"', "Cache-Control": "no-store"})


@router.get("/centres/{centre_id}/events", response_model=list[AirlockEventOut])
def centre_events(centre_id: int, db: Session = Depends(get_db), _user: User = Depends(can_read)) -> list[AirlockEventOut]:
    rows = db.scalars(select(AirlockEvent).where(AirlockEvent.centre_id == centre_id)
                      .order_by(AirlockEvent.seq.desc()).limit(200))
    return [AirlockEventOut(event_id=e.event_id, seq=e.seq, kind=e.kind, hash=e.hash, device_time=e.device_time,
                            received_at=e.received_at, received_by=e.received_by, capsule_code=e.capsule_code,
                            data=json.loads(e.body).get("data") or {}) for e in rows]
