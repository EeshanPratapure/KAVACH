"""Paper DNA registry and leak investigation API (Phase 9) — Audit Officer only.

/api/forensics/overview                      investigations, registry papers, limits
/api/forensics/registry/*                    registry records and variants (no mappings), lookup, integrity check
/api/forensics/investigations/*              cases, evidence upload (OCR + matching), reviewed text, re-analysis,
                                             notes, status, original evidence download, PDF report

Every endpoint needs `forensics.investigate`, which only the AUDIT_OFFICER role holds. No response ever
contains a variant's full question/option order or an answer key. Views, file downloads, lookups,
integrity checks and exports are written to the case history and the hash-chained audit log.
"""

import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload
from starlette.concurrency import run_in_threadpool

from config import settings
from database import get_db, transaction
from models import (DnaPaperRecord, DnaRegistryEntry, EvidenceFile, Exam, ForensicAnalysis, Investigation,
                    InvestigationEntry, User)
from schemas.forensics import (AnalyseIn, AnalysisOut, AnalysisSummary, EntryOut, EvidenceOut, ExamRef,
                               ForensicsOverview, InvestigationIn, InvestigationOut, InvestigationPatch,
                               InvestigationSummary, NoteIn, RegistryEntryOut, RegistryEntryPage,
                               RegistryRecordOut, RegistryVerifyOut, ReviewTextIn)
from services import forensic_report, ocr
from services import forensics as fx
from services.audit import log_event
from services.auth import actor_label, require
from utils.hashing import sha256_hex

router = APIRouter(prefix="/api/forensics", tags=["forensics"])
can_investigate = require("forensics.investigate")

CONTENT_TYPES = {"pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
VIEW_LOG_MINUTES = 10


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


# ---------------- registry ----------------

def _record_out(r: DnaPaperRecord) -> RegistryRecordOut:
    return RegistryRecordOut(
        id=r.id, paper_code=r.paper_code, paper_version=r.paper_version, paper_sha256=r.paper_sha256,
        exam_id=r.exam_id, exam_code=r.exam_code, exam_name=r.exam_name, exam_date=r.exam_date,
        questions=r.questions, status=r.status, variants=len(r.entries),
        active_variants=sum(1 for e in r.entries if e.status == "active"), registered_at=r.registered_at,
        discarded_at=r.discarded_at)


def _entry_out(e: DnaRegistryEntry) -> RegistryEntryOut:
    r = e.record
    return RegistryEntryOut(
        id=e.id, record_id=r.id, paper_code=r.paper_code, paper_version=r.paper_version, exam_code=r.exam_code,
        variant_code=e.variant_code, centre_code=e.centre_code, centre_name=e.centre_name,
        centre_city=e.centre_city, centre_mode=e.centre_mode, fingerprint=e.fingerprint, status=e.status,
        registered_at=e.registered_at, discarded_at=e.discarded_at)


def _records(db: Session) -> list[DnaPaperRecord]:
    return list(db.scalars(select(DnaPaperRecord).options(selectinload(DnaPaperRecord.entries))
                           .order_by(DnaPaperRecord.id.desc())))


def _synced(db: Session) -> None:
    with transaction(db):
        fx.sync(db)


@router.get("/registry/records/{record_id}/variants", response_model=RegistryEntryPage)
def registry_variants(record_id: int, q: str = "", page: int = 1, page_size: int = 50,
                      db: Session = Depends(get_db), _user: User = Depends(can_investigate)) -> RegistryEntryPage:
    record = db.get(DnaPaperRecord, record_id)
    if record is None:
        raise HTTPException(404, "Registry record not found.")
    page, page_size = max(page, 1), min(max(page_size, 1), 100)
    stmt = select(DnaRegistryEntry).where(DnaRegistryEntry.record_id == record_id)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(DnaRegistryEntry.variant_code.ilike(like), DnaRegistryEntry.centre_code.ilike(like),
                              DnaRegistryEntry.centre_name.ilike(like), DnaRegistryEntry.centre_city.ilike(like),
                              DnaRegistryEntry.fingerprint.ilike(f"{q.strip().lower()}%")))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.options(selectinload(DnaRegistryEntry.record)).order_by(DnaRegistryEntry.variant_code)
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return RegistryEntryPage(items=[_entry_out(e) for e in rows], total=total or 0, page=page, page_size=page_size)


@router.get("/registry/lookup", response_model=list[RegistryEntryOut])
def registry_lookup(q: str, db: Session = Depends(get_db), user: User = Depends(can_investigate)) -> list[RegistryEntryOut]:
    """Find variants by fingerprint (at least 8 hex characters) or by variant / centre code."""
    term = q.strip()
    if len(term) < 4:
        raise HTTPException(422, "Enter at least 8 characters of a fingerprint, or a variant or centre code.")
    _synced(db)
    if re.fullmatch(r"[0-9a-fA-F]{8,64}", term):
        cond = DnaRegistryEntry.fingerprint.like(f"{term.lower()}%")
    else:
        cond = or_(func.upper(DnaRegistryEntry.variant_code) == term.upper(),
                   func.upper(DnaRegistryEntry.centre_code) == term.upper())
    rows = db.scalars(select(DnaRegistryEntry).where(cond).options(selectinload(DnaRegistryEntry.record))
                      .order_by(DnaRegistryEntry.id.desc()).limit(50)).all()
    log_event(db, category="forensics", action="Paper DNA registry lookup", actor=actor_label(user), target=term[:64],
              details={"results": len(rows)})
    return [_entry_out(e) for e in rows]


@router.post("/registry/records/{record_id}/verify", response_model=RegistryVerifyOut)
def registry_verify(record_id: int, db: Session = Depends(get_db), user: User = Depends(can_investigate)) -> RegistryVerifyOut:
    record = db.scalar(select(DnaPaperRecord).where(DnaPaperRecord.id == record_id)
                       .options(selectinload(DnaPaperRecord.entries)))
    if record is None:
        raise HTTPException(404, "Registry record not found.")
    report = fx.verify_record(record)
    log_event(db, category="forensics", action="Paper DNA registry verified", actor=actor_label(user),
              target=record.paper_code, severity="info" if report["ok"] else "critical",
              details={"version": record.paper_version, "ok": report["ok"], "variants": report["variants_checked"],
                       "failures": len(report["failures"])})
    return RegistryVerifyOut(record_id=record.id, paper_code=record.paper_code, **report)


# ---------------- investigations: helpers ----------------

def _exam_ref(db: Session, exam_id: int | None) -> ExamRef | None:
    if not exam_id:
        return None
    exam = db.get(Exam, exam_id)
    if exam is not None:
        return ExamRef(id=exam.id, code=exam.code, name=exam.name)
    rec = db.scalar(select(DnaPaperRecord).where(DnaPaperRecord.exam_id == exam_id).limit(1))
    return ExamRef(id=exam_id, code=rec.exam_code, name=rec.exam_name) if rec else None


def _investigation(db: Session, inv_id: int) -> Investigation:
    inv = db.scalar(select(Investigation).where(Investigation.id == inv_id).options(
        selectinload(Investigation.evidence).selectinload(EvidenceFile.analyses),
        selectinload(Investigation.entries)).execution_options(populate_existing=True))
    if inv is None:
        raise HTTPException(404, "Investigation not found.")
    return inv


def _evidence(inv: Investigation, evidence_id: int) -> EvidenceFile:
    ev = next((e for e in inv.evidence if e.id == evidence_id), None)
    if ev is None:
        raise HTTPException(404, "Evidence not found in this investigation.")
    return ev


def _writable(inv: Investigation) -> None:
    if inv.status == "closed":
        raise HTTPException(409, "This investigation is closed. Reopen it to add evidence, analyses or notes.")


def _entry(db: Session, inv: Investigation, user: User, kind: str, text: str, details: dict | None = None) -> None:
    db.add(InvestigationEntry(investigation_id=inv.id, kind=kind, actor=actor_label(user), actor_user_id=user.id,
                              at=_now(), text=text, details=details or {}))
    inv.updated_at = _now()


def _summary_fields(db: Session, inv: Investigation) -> dict:
    latest = None
    for ev in inv.evidence:
        for a in ev.analyses:
            if latest is None or a.id > latest.id:
                latest = a
    return {"id": inv.id, "code": inv.code, "title": inv.title, "status": inv.status,
            "exam": _exam_ref(db, inv.exam_id), "evidence": len(inv.evidence),
            "latest_outcome": latest.outcome if latest else None, "latest_lead": latest.top_label if latest else "",
            "created_by": inv.created_by, "created_at": inv.created_at, "updated_at": inv.updated_at}


def _analysis_summary(a: ForensicAnalysis) -> AnalysisSummary:
    return AnalysisSummary(id=a.id, run_no=a.run_no, text_source=a.text_source, outcome=a.outcome,
                           top_label=a.top_label, created_by=a.created_by, created_at=a.created_at)


def _analysis_out(a: ForensicAnalysis) -> AnalysisOut:
    return AnalysisOut(**_analysis_summary(a).model_dump(), text_sha256=a.text_sha256, result=a.result)


def _evidence_out(ev: EvidenceFile) -> EvidenceOut:
    return EvidenceOut(
        id=ev.id, filename=ev.filename, kind=ev.kind, content_type=ev.content_type, size=ev.size, sha256=ev.sha256,
        pages=ev.pages, ocr_method=ev.ocr_method, ocr_text=ev.ocr_text, ocr_warnings=list(ev.ocr_warnings or []),
        reviewed_text=ev.reviewed_text, reviewed_by=ev.reviewed_by, reviewed_at=ev.reviewed_at,
        uploaded_by=ev.uploaded_by, uploaded_at=ev.uploaded_at,
        analyses=[_analysis_summary(a) for a in ev.analyses],
        latest=_analysis_out(ev.analyses[-1]) if ev.analyses else None)


def _out(db: Session, inv: Investigation) -> InvestigationOut:
    return InvestigationOut(
        **_summary_fields(db, inv), description=inv.description, closed_at=inv.closed_at,
        evidence_files=[_evidence_out(e) for e in inv.evidence],
        history=[EntryOut(id=h.id, kind=h.kind, actor=h.actor, at=h.at, text=h.text, details=h.details or {})
                 for h in reversed(inv.entries)])


def _run_analysis(db: Session, inv: Investigation, ev: EvidenceFile, source: str, user: User) -> ForensicAnalysis:
    text = ev.ocr_text if source == "ocr" else ev.reviewed_text
    if text is None:
        raise HTTPException(409, "There is no reviewed text for this evidence yet.")
    result = fx.analyse(db, text, inv.exam_id)
    result["text_source"] = source
    top = result["candidates"][0] if result["candidates"] and result["outcome"] in ("strong", "moderate") else None
    label = f"{top['variant_code']} · {top['centre']['code']}" if top else ""
    a = ForensicAnalysis(
        evidence_id=ev.id, run_no=len(ev.analyses) + 1, text_source=source, text_sha256=result["text_sha256"],
        outcome=result["outcome"], record_id=(result["paper"] or {}).get("record_id"),
        top_entry_id=top["entry_id"] if top else None, top_label=label, result=result,
        created_by=actor_label(user), created_at=_now())
    db.add(a)
    ev.analyses.append(a)
    q = result["quality"]
    _entry(db, inv, user, "analysis",
           f"Analysis run {a.run_no} on {ev.filename} ({source} text): {result['outcome_text']}",
           {"evidence_id": ev.id, "outcome": a.outcome, "lead": label, "questions": q["questions_identified"],
            "margin_bits": result["margin_bits"]})
    log_event(db, category="forensics", action="Leak evidence analysed", actor=actor_label(user), target=inv.code,
              severity="warning" if a.outcome in ("strong", "moderate") else "info",
              details={"evidence": ev.sha256[:16], "run": a.run_no, "source": source, "outcome": a.outcome,
                       "lead": label, "questions": q["questions_identified"]}, commit=False)
    return a


# ---------------- investigations: endpoints ----------------

@router.get("/overview", response_model=ForensicsOverview)
def overview(db: Session = Depends(get_db), _user: User = Depends(can_investigate)) -> ForensicsOverview:
    _synced(db)
    invs = db.scalars(select(Investigation).options(
        selectinload(Investigation.evidence).selectinload(EvidenceFile.analyses))
        .order_by(Investigation.updated_at.desc())).all()
    records = _records(db)
    counts = {s: 0 for s in ("open", "in_review", "escalated", "closed")}
    for i in invs:
        counts[i.status] = counts.get(i.status, 0) + 1
    exams: dict[int, ExamRef] = {}
    for r in records:
        if r.exam_id and r.exam_id not in exams:
            exams[r.exam_id] = ExamRef(id=r.exam_id, code=r.exam_code, name=r.exam_name)
    return ForensicsOverview(
        investigations=[InvestigationSummary(**_summary_fields(db, i)) for i in invs], counts=counts,
        registry=[_record_out(r) for r in records], exams=list(exams.values()),
        limits={"max_mb": settings.evidence_max_mb, "max_pdf_pages": settings.evidence_max_pdf_pages,
                "types": ["PDF", "PNG", "JPG"], "ocr": ocr.ocr_status()[1], "disclaimer": fx.DISCLAIMER})


@router.post("/investigations", response_model=InvestigationOut, status_code=201)
def create(data: InvestigationIn, db: Session = Depends(get_db), user: User = Depends(can_investigate)) -> InvestigationOut:
    with transaction(db):
        if data.exam_id and _exam_ref(db, data.exam_id) is None:
            raise HTTPException(404, "Exam not found.")
        year = _now().year
        n = db.scalar(select(func.count()).select_from(Investigation)
                      .where(Investigation.code.like(f"INV-{year}-%"))) or 0
        stamp = _now()
        inv = Investigation(code=f"INV-{year}-{n + 1:04d}", title=data.title.strip(),
                            description=data.description.strip(), exam_id=data.exam_id, status="open",
                            created_by_user_id=user.id, created_by=actor_label(user), created_at=stamp,
                            updated_at=stamp)
        db.add(inv)
        db.flush()
        _entry(db, inv, user, "created", f"Investigation opened: {inv.title}", {"exam_id": data.exam_id})
        log_event(db, category="forensics", action="Investigation opened", actor=actor_label(user), target=inv.code,
                  details={"title": inv.title, "exam_id": data.exam_id}, commit=False)
    return _out(db, _investigation(db, inv.id))


@router.get("/investigations/{inv_id}", response_model=InvestigationOut)
def detail(inv_id: int, db: Session = Depends(get_db), user: User = Depends(can_investigate)) -> InvestigationOut:
    inv = _investigation(db, inv_id)
    # Record who looked at the case (at most once per user per 10 minutes, so refreshes don't flood it).
    recent = [h for h in inv.entries if h.kind == "viewed" and h.actor_user_id == user.id
              and _utc(h.at) > _now() - timedelta(minutes=VIEW_LOG_MINUTES)]
    if not recent:
        with transaction(db):
            _entry(db, inv, user, "viewed", "Investigation and evidence viewed")
            log_event(db, category="forensics", action="Investigation viewed", actor=actor_label(user),
                      target=inv.code, commit=False)
        inv = _investigation(db, inv_id)
    return _out(db, inv)


@router.patch("/investigations/{inv_id}", response_model=InvestigationOut)
def set_status(inv_id: int, data: InvestigationPatch, db: Session = Depends(get_db),
               user: User = Depends(can_investigate)) -> InvestigationOut:
    with transaction(db):
        inv = _investigation(db, inv_id)
        if data.status == inv.status:
            raise HTTPException(409, f"The investigation is already {inv.status.replace('_', ' ')}.")
        reason = data.reason.strip()
        if (data.status == "closed" or inv.status == "closed") and len(reason) < 5:
            raise HTTPException(422, "Give a reason (at least 5 characters) to close or reopen an investigation.")
        old = inv.status
        inv.status = data.status
        inv.closed_at = _now() if data.status == "closed" else None
        text = f"Status changed from {old.replace('_', ' ')} to {data.status.replace('_', ' ')}"
        _entry(db, inv, user, "status", text + (f": {reason}" if reason else ""), {"from": old, "to": data.status})
        log_event(db, category="forensics", action="Investigation status changed", actor=actor_label(user),
                  target=inv.code, details={"from": old, "to": data.status, "reason": reason}, commit=False)
    return _out(db, _investigation(db, inv_id))


@router.post("/investigations/{inv_id}/notes", response_model=InvestigationOut)
def add_note(inv_id: int, data: NoteIn, db: Session = Depends(get_db), user: User = Depends(can_investigate)) -> InvestigationOut:
    with transaction(db):
        inv = _investigation(db, inv_id)
        _writable(inv)
        _entry(db, inv, user, "note", data.text.strip())
        log_event(db, category="forensics", action="Investigation note added", actor=actor_label(user),
                  target=inv.code, details={"characters": len(data.text.strip())}, commit=False)
    return _out(db, _investigation(db, inv_id))


@router.post("/investigations/{inv_id}/evidence", response_model=EvidenceOut, status_code=201)
async def upload_evidence(inv_id: int, file: UploadFile = File(...), db: Session = Depends(get_db),
                          user: User = Depends(can_investigate)) -> EvidenceOut:
    inv = _investigation(db, inv_id)
    _writable(inv)
    limit = settings.evidence_max_mb * 1024 * 1024
    data = await file.read(limit + 1)
    filename = (file.filename or "evidence").replace("\\", "/").split("/")[-1][:120]
    kind = ocr.validate_upload(filename, data, settings.evidence_max_mb)  # type, magic bytes, size
    try:
        extracted = await run_in_threadpool(ocr.extract, filename, data, max_mb=settings.evidence_max_mb,
                                            max_pages=settings.evidence_max_pdf_pages)
    except HTTPException as exc:
        if exc.status_code != 503:  # corrupt, too many pages, password-protected...
            raise
        # OCR engine unavailable: keep the evidence; the investigator can type the text in.
        extracted = {"kind": kind, "pages": 1, "method": "none", "text": "", "warnings": [str(exc.detail)]}
    digest = sha256_hex(data)
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    content_type = CONTENT_TYPES["pdf"] if kind == "pdf" else CONTENT_TYPES.get(ext, "application/octet-stream")
    with transaction(db):
        inv = _investigation(db, inv_id)
        _writable(inv)
        stored, nonce, kid = fx.store_evidence(inv.code, data, digest)
        ev = EvidenceFile(
            investigation_id=inv.id, filename=filename, kind=kind, content_type=content_type, size=len(data),
            sha256=digest, stored_name=stored, key_id=kid, nonce=nonce, pages=extracted["pages"],
            ocr_method=extracted["method"], ocr_text=extracted["text"], ocr_warnings=extracted["warnings"],
            uploaded_by_user_id=user.id, uploaded_by=actor_label(user), uploaded_at=_now())
        db.add(ev)
        inv.evidence.append(ev)
        db.flush()
        _entry(db, inv, user, "evidence", f"Evidence uploaded: {filename} ({len(data):,} bytes, "
                                          f"{extracted['method']})", {"evidence_id": ev.id, "sha256": digest})
        log_event(db, category="forensics", action="Leak evidence uploaded", actor=actor_label(user), target=inv.code,
                  details={"file": filename, "sha256": digest, "size": len(data), "kind": kind,
                           "method": extracted["method"], "characters": len(extracted["text"])}, commit=False)
        _run_analysis(db, inv, ev, "ocr", user)
    inv = _investigation(db, inv_id)
    return _evidence_out(_evidence(inv, ev.id))


@router.get("/investigations/{inv_id}/evidence/{evidence_id}/file")
def evidence_file(inv_id: int, evidence_id: int, db: Session = Depends(get_db),
                  user: User = Depends(can_investigate)) -> Response:
    inv = _investigation(db, inv_id)
    ev = _evidence(inv, evidence_id)
    data = fx.read_evidence(inv.code, ev)  # decrypts and re-checks the SHA-256
    with transaction(db):
        _entry(db, inv, user, "file", f"Original evidence opened: {ev.filename}", {"evidence_id": ev.id})
        log_event(db, category="forensics", action="Leak evidence file accessed", actor=actor_label(user),
                  target=inv.code, details={"file": ev.filename, "sha256": ev.sha256}, commit=False)
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", ev.filename)
    return Response(content=data, media_type=ev.content_type, headers={
        "Content-Disposition": f'inline; filename="{safe}"', "X-Evidence-SHA256": ev.sha256,
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.put("/investigations/{inv_id}/evidence/{evidence_id}/review", response_model=EvidenceOut)
def review_text(inv_id: int, evidence_id: int, data: ReviewTextIn, db: Session = Depends(get_db),
                user: User = Depends(can_investigate)) -> EvidenceOut:
    """Save investigator-corrected text (the OCR text is kept unchanged) and analyse it."""
    with transaction(db):
        inv = _investigation(db, inv_id)
        _writable(inv)
        ev = _evidence(inv, evidence_id)
        ev.reviewed_text, ev.reviewed_by, ev.reviewed_at = data.text, actor_label(user), _now()
        _entry(db, inv, user, "review", f"Reviewed text saved for {ev.filename} ({len(data.text):,} characters)",
               {"evidence_id": ev.id, "sha256": sha256_hex(data.text.encode('utf-8'))})
        _run_analysis(db, inv, ev, "reviewed", user)
    return _evidence_out(_evidence(_investigation(db, inv_id), evidence_id))


@router.post("/investigations/{inv_id}/evidence/{evidence_id}/analyse", response_model=EvidenceOut)
def analyse(inv_id: int, evidence_id: int, data: AnalyseIn, db: Session = Depends(get_db),
            user: User = Depends(can_investigate)) -> EvidenceOut:
    with transaction(db):
        inv = _investigation(db, inv_id)
        _writable(inv)
        _run_analysis(db, inv, _evidence(inv, evidence_id), data.source, user)
    return _evidence_out(_evidence(_investigation(db, inv_id), evidence_id))


@router.get("/investigations/{inv_id}/analyses/{analysis_id}", response_model=AnalysisOut)
def analysis(inv_id: int, analysis_id: int, db: Session = Depends(get_db),
             _user: User = Depends(can_investigate)) -> AnalysisOut:
    inv = _investigation(db, inv_id)
    for ev in inv.evidence:
        for a in ev.analyses:
            if a.id == analysis_id:
                return _analysis_out(a)
    raise HTTPException(404, "Analysis not found in this investigation.")


@router.get("/investigations/{inv_id}/report.pdf")
def report(inv_id: int, db: Session = Depends(get_db), user: User = Depends(can_investigate)) -> Response:
    inv = _investigation(db, inv_id)
    exam = _exam_ref(db, inv.exam_id)
    with transaction(db):
        _entry(db, inv, user, "exported", "Investigation report exported (PDF)")
        log_event(db, category="forensics", action="Investigation report exported", actor=actor_label(user),
                  target=inv.code, severity="warning", details={"evidence": len(inv.evidence)}, commit=False)
    inv = _investigation(db, inv_id)
    content = forensic_report.build(inv, f"{exam.code} · {exam.name}" if exam else "", inv.evidence,
                                    list(inv.entries), actor_label(user))
    return Response(content=content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{inv.code}-report.pdf"', "Cache-Control": "no-store"})
