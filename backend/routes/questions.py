"""Question Vault API (Phase 3): list, create, edit, delete, review, AI generation and OCR import.

Access (Phase 4): the Exam Controller (and Super Admin) see and manage every question. A Question
Setter sees only their own questions, may edit or delete only their own drafts/rejected questions,
and may submit them for review. Nobody may approve, reject or clear a question they wrote."""

from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, joinedload

from config import settings
from database import get_db
from models import Question, Setter, Topic, User
from schemas.questions import (
    AiStatus,
    BulkCreate,
    BulkResult,
    GenerateRequest,
    GenerateResult,
    GenerationRejected,
    OcrResult,
    OcrStatus,
    ParseRequest,
    ParseResult,
    QuestionCreate,
    QuestionOut,
    QuestionPage,
    QuestionStats,
    QuestionUpdate,
    ReviewRequest,
    ReviewResult,
    ReviewSkip,
    ScanResult,
)
from services import gemini, ocr
from services.audit import log_event
from services.auth import actor_label, require
from services.duplicates import scan_bank
from services.mcq_parser import parse_mcqs
from services.question_bank import (
    create_question,
    eligible_for_paper,
    ensure_deletable,
    get_question,
    get_setter,
    get_topic,
    review,
    to_out_many,
    update_question,
)
from utils.hashing import sha256_hex

router = APIRouter(prefix="/api/questions", tags=["questions"])

SORTS = {
    "code": Question.code,
    "created_at": Question.created_at,
    "updated_at": func.coalesce(Question.updated_at, Question.created_at),
    "difficulty": case({"easy": 0, "medium": 1, "hard": 2}, value=Question.difficulty),
    "status": Question.status,
    "topic": Topic.code,
    "setter": Setter.code,
}


def _count_if(cond):
    return func.sum(case((cond, 1), else_=0))


# Who may do what (checked on the server for every request).
can_read = require("questions.read_all", "questions.read_own", any_of=True)
can_write = require("questions.manage", "questions.write_own", any_of=True)
can_review_or_submit = require("questions.review", "questions.manage", "questions.submit_own", any_of=True)
can_manage = require("questions.manage")
can_see_integrations = require("questions.manage", "system.read", any_of=True)

SETTER_EDITABLE = {"draft", "rejected"}  # a setter cannot change a question under review or approved


def _own_setter_id(user: User) -> int | None:
    """None when the user may see every question; otherwise the only setter id they may access."""
    if user.can("questions.read_all"):
        return None
    if user.setter_id is None:
        raise HTTPException(403, "This account is not linked to a question setter.")
    return user.setter_id


def _visible_question(db: Session, user: User, question_id: int) -> Question:
    q = get_question(db, question_id)
    own = _own_setter_id(user)
    if own is not None and q.setter_id != own:
        raise HTTPException(404, f"Question {question_id} not found.")  # don't reveal other setters' work
    return q


def _ensure_setter_may_change(user: User, q: Question, verb: str) -> None:
    if user.can("questions.manage"):
        return
    if q.setter_id != user.setter_id:
        raise HTTPException(404, f"Question {q.id} not found.")
    if q.status not in SETTER_EDITABLE:
        raise HTTPException(409, f"You can only {verb} your drafts and rejected questions (this one is {q.status}).")


@router.get("", response_model=QuestionPage)
def list_questions(
    db: Session = Depends(get_db),
    user: User = Depends(can_read),
    search: str = Query("", max_length=200),
    topic_id: int | None = None,
    setter_id: int | None = None,
    status: Literal["draft", "pending", "approved", "rejected"] | None = None,
    difficulty: Literal["easy", "medium", "hard"] | None = None,
    source: Literal["manual", "ai", "ocr", "seed"] | None = None,
    duplicates: bool = False,
    sort: Literal["code", "created_at", "updated_at", "difficulty", "status", "topic", "setter"] = "updated_at",
    order: Literal["asc", "desc"] = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> QuestionPage:
    own = _own_setter_id(user)
    if own is not None:
        setter_id = own  # setters only ever see their own questions
    stmt = select(Question).join(Topic, Question.topic_id == Topic.id).join(Setter, Question.setter_id == Setter.id)
    if search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Question.text.ilike(like), Question.code.ilike(like), Question.subtopic.ilike(like)))
    if topic_id is not None:
        stmt = stmt.where(Question.topic_id == topic_id)
    if setter_id is not None:
        stmt = stmt.where(Question.setter_id == setter_id)
    if status is not None:
        stmt = stmt.where(Question.status == status)
    if difficulty is not None:
        stmt = stmt.where(Question.difficulty == difficulty)
    if source is not None:
        stmt = stmt.where(Question.source == source)
    if duplicates:
        stmt = stmt.where(Question.duplicate_status == "suspected")

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    col = SORTS[sort]
    stmt = stmt.order_by(col.asc() if order == "asc" else col.desc(), Question.id.desc())
    stmt = stmt.options(joinedload(Question.topic), joinedload(Question.setter))
    rows = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return QuestionPage(items=to_out_many(db, list(rows)), total=total, page=page, page_size=page_size)


@router.get("/stats", response_model=QuestionStats)
def question_stats(db: Session = Depends(get_db), user: User = Depends(can_read)) -> QuestionStats:
    own = _own_setter_id(user)
    scope = (lambda stmt: stmt.where(Question.setter_id == own)) if own is not None else (lambda stmt: stmt)
    row = db.execute(
        scope(select(
            func.count(Question.id),
            _count_if(Question.status == "draft"),
            _count_if(Question.status == "pending"),
            _count_if(Question.status == "approved"),
            _count_if(Question.status == "rejected"),
            _count_if(Question.duplicate_status == "suspected"),
        ))
    ).one()
    by_source = dict(db.execute(scope(select(Question.source, func.count(Question.id))).group_by(Question.source)).all())
    eligible = db.scalar(scope(eligible_for_paper(select(func.count(Question.id))))) or 0
    total, draft, pending, approved, rejected, dups = (v or 0 for v in row)
    return QuestionStats(total=total, draft=draft, pending=pending, approved=approved, rejected=rejected,
                         duplicates=dups, eligible_for_paper=eligible, by_source=by_source)


@router.get("/ai-status", response_model=AiStatus)
def ai_status(_user: User = Depends(can_see_integrations)) -> AiStatus:
    return AiStatus(configured=gemini.is_configured(), model=settings.gemini_model)


@router.get("/ocr-status", response_model=OcrStatus)
def ocr_status(_user: User = Depends(can_see_integrations)) -> OcrStatus:
    available, detail = ocr.ocr_status()
    return OcrStatus(available=available, engine="PaddleOCR + PyMuPDF", detail=detail,
                     max_mb=settings.upload_max_mb, max_pdf_pages=settings.upload_max_pdf_pages)


@router.post("", response_model=QuestionOut, status_code=201)
def create(data: QuestionCreate, db: Session = Depends(get_db), user: User = Depends(can_write)) -> QuestionOut:
    if not user.can("questions.manage"):
        if user.setter_id is None or data.setter_id != user.setter_id:
            raise HTTPException(403, "Setters can only create questions under their own name.")
        if data.source != "manual":
            raise HTTPException(403, "Setters can only create questions manually.")
        if data.status == "pending" and not user.can("questions.submit_own"):
            raise HTTPException(403, "Your role cannot submit questions for review.")
    q = create_question(db, data)
    log_event(db, category="question", action="Question created", actor=actor_label(user), target=q.code,
              details={"status": q.status, "source": q.source, "duplicate": q.duplicate_status}, commit=False)
    db.commit()
    return to_out_many(db, [q])[0]


@router.post("/bulk", response_model=BulkResult, status_code=201)
def create_bulk(data: BulkCreate, db: Session = Depends(get_db), user: User = Depends(can_manage)) -> BulkResult:
    created = [create_question(db, item) for item in data.items]
    flagged = sum(1 for q in created if q.duplicate_status == "suspected")
    log_event(db, category="question", action="Questions imported", actor=actor_label(user),
              target=f"{len(created)} questions",
              details={"codes": [q.code for q in created], "sources": sorted({q.source for q in created}),
                       "duplicates_flagged": flagged}, commit=False)
    db.commit()
    return BulkResult(created=to_out_many(db, created), duplicates_flagged=flagged)


@router.post("/review", response_model=ReviewResult)
def review_questions(data: ReviewRequest, db: Session = Depends(get_db),
                     user: User = Depends(can_review_or_submit)) -> ReviewResult:
    reviewing = data.action != "submit"
    if reviewing and not user.can("questions.review"):
        raise HTTPException(403, f"Your role ({user.role.name}) cannot approve, reject or clear questions.")
    if not reviewing and not (user.can("questions.manage") or user.can("questions.submit_own")):
        raise HTTPException(403, f"Your role ({user.role.name}) cannot submit questions.")
    if data.action == "reject" and not data.note.strip():
        raise HTTPException(422, "Give a short reason when rejecting questions.")
    found = {q.id: q for q in db.scalars(select(Question).where(Question.id.in_(data.ids)))}
    updated, skipped = [], []
    for qid in dict.fromkeys(data.ids):  # keep order, drop repeats
        q = found.get(qid)
        if q is None or (not reviewing and not user.can("questions.manage") and q.setter_id != user.setter_id):
            skipped.append(ReviewSkip(id=qid, code=None, reason="not found"))
            continue
        if reviewing and user.setter_id is not None and q.setter_id == user.setter_id:
            skipped.append(ReviewSkip(id=qid, code=q.code, reason="you cannot review a question you wrote"))
            continue
        reason = review(q, data.action, data.note.strip())
        if reason:
            skipped.append(ReviewSkip(id=qid, code=q.code, reason=reason))
        else:
            updated.append(q)
    if updated:
        labels = {"submit": "Questions submitted for review", "approve": "Questions approved",
                  "reject": "Questions rejected", "clear_duplicate": "Duplicate flags cleared"}
        log_event(db, category="question", action=labels[data.action], actor=actor_label(user),
                  target=updated[0].code if len(updated) == 1 else f"{len(updated)} questions",
                  severity="warning" if data.action == "clear_duplicate" else "info",
                  details={"codes": [q.code for q in updated], "note": data.note.strip()}, commit=False)
    db.commit()
    return ReviewResult(action=data.action, updated=to_out_many(db, updated), skipped=skipped)


@router.post("/scan-duplicates", response_model=ScanResult)
def scan_duplicates(db: Session = Depends(get_db), user: User = Depends(require("questions.review"))) -> ScanResult:
    result = scan_bank(db)
    log_event(db, category="question", action="Duplicate scan completed", actor=actor_label(user), target="question bank",
              severity="warning" if result["newly_flagged"] else "info", details=result, commit=False)
    db.commit()
    return ScanResult(**result)


@router.post("/generate", response_model=GenerateResult, status_code=201)
def generate_questions(data: GenerateRequest, db: Session = Depends(get_db),
                       user: User = Depends(can_manage)) -> GenerateResult:
    topic = get_topic(db, data.topic_id)
    get_setter(db, data.setter_id)
    # A sample of existing stems helps the model avoid repeating the bank.
    avoid = db.scalars(
        select(Question.text).where(Question.topic_id == topic.id).order_by(func.random()).limit(15)
    ).all()
    generated = gemini.generate(topic.name, topic.description, data.subtopic, data.difficulty, data.count,
                                data.instructions, list(avoid))

    created, rejected = [], []
    for i, item in enumerate(generated[: data.count]):
        try:
            payload = QuestionCreate(
                text=item.question, options=item.options, correct_index=item.correct_index,
                explanation=item.explanation, subtopic=(item.subtopic or data.subtopic)[:120],
                difficulty=data.difficulty, topic_id=topic.id, setter_id=data.setter_id, status="draft",
            )
        except ValueError as exc:  # pydantic ValidationError is a ValueError
            reason = exc.errors()[0]["msg"] if hasattr(exc, "errors") else str(exc)
            rejected.append(GenerationRejected(index=i + 1, text=item.question[:200], reason=reason))
            continue
        created.append(create_question(db, payload, source="ai", source_detail=settings.gemini_model))

    flagged = sum(1 for q in created if q.duplicate_status == "suspected")
    log_event(db, category="question", action="AI questions generated", actor=actor_label(user),
              target=f"{len(created)} drafts · {topic.code}",
              details={"model": settings.gemini_model, "requested": data.count, "saved": len(created),
                       "rejected": len(rejected), "duplicates_flagged": flagged, "difficulty": data.difficulty},
              commit=False)
    db.commit()
    return GenerateResult(model=settings.gemini_model, requested=data.count, created=to_out_many(db, created),
                          rejected=rejected, duplicates_flagged=flagged)


@router.post("/parse", response_model=ParseResult)
def parse_text(data: ParseRequest, _user: User = Depends(can_manage)) -> ParseResult:
    return ParseResult(candidates=parse_mcqs(data.text))


@router.post("/ocr", response_model=OcrResult)
async def ocr_upload(file: UploadFile = File(...), db: Session = Depends(get_db),
                     user: User = Depends(can_manage)) -> OcrResult:
    limit = settings.upload_max_mb * 1024 * 1024
    data = await file.read(limit + 1)
    filename = (file.filename or "upload").replace("\\", "/").split("/")[-1][:120]
    from starlette.concurrency import run_in_threadpool

    result = await run_in_threadpool(ocr.extract, filename, data)
    digest = sha256_hex(data)
    log_event(db, category="question", action="Document text extracted", actor=actor_label(user), target=filename,
              details={"sha256": digest, "kind": result["kind"], "pages": result["pages"],
                       "method": result["method"], "characters": len(result["text"])})
    return OcrResult(filename=filename, sha256=digest, candidates=parse_mcqs(result["text"]), **result)


@router.get("/{question_id}", response_model=QuestionOut)
def get_one(question_id: int, db: Session = Depends(get_db), user: User = Depends(can_read)) -> QuestionOut:
    return to_out_many(db, [_visible_question(db, user, question_id)])[0]


@router.patch("/{question_id}", response_model=QuestionOut)
def edit(question_id: int, data: QuestionUpdate, db: Session = Depends(get_db),
         user: User = Depends(can_write)) -> QuestionOut:
    q = get_question(db, question_id)
    _ensure_setter_may_change(user, q, "edit")
    if not user.can("questions.manage") and data.setter_id not in (None, user.setter_id):
        raise HTTPException(403, "Setters cannot reassign a question to another setter.")
    notes = update_question(db, q, data)
    log_event(db, category="question", action="Question edited", actor=actor_label(user), target=q.code,
              details={"fields": sorted(data.model_dump(exclude_unset=True, exclude_none=True)), "notes": notes},
              commit=False)
    db.commit()
    return to_out_many(db, [q])[0]


@router.delete("/{question_id}", status_code=204)
def delete(question_id: int, db: Session = Depends(get_db), user: User = Depends(can_write)) -> Response:
    q = get_question(db, question_id)
    _ensure_setter_may_change(user, q, "delete")
    ensure_deletable(db, q)
    code, status = q.code, q.status
    # Questions that pointed at this one as their "original" keep their flag but lose the link.
    for other in db.scalars(select(Question).where(Question.duplicate_of_id == q.id)):
        other.duplicate_of_id = None
    db.delete(q)
    log_event(db, category="question", action="Question deleted", actor=actor_label(user), target=code,
              severity="warning", details={"status": status}, commit=False)
    db.commit()
    return Response(status_code=204)
