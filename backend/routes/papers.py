"""Exam configuration, paper generation, centre variants (Paper DNA) and PDF export — Phase 5.

Access: every endpoint needs `papers.generate` (Exam Controller only). Centre operators, trustees,
setters, auditors and the Super Admin get 403. No endpoint returns a variant's mapping.
Every change runs in one database transaction: it is saved completely or not at all.
"""

from collections import Counter, defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from database import get_db, transaction
from models import Centre, Exam, Paper, PaperDNA, PaperVariant, Question, Topic, User
from schemas.papers import (
    Candidate,
    CentreBrief,
    ExamCreate,
    ExamOut,
    ExamSetup,
    ExamUpdate,
    PaperOut,
    PaperSummary,
    ReplaceRequest,
    ReplaceResult,
    Rules,
    TopicSetup,
    VariantOut,
)
from schemas.questions import Ref
from services import forensics as dna_registry
from services import paper_dna as dna
from services import paper_generator as gen
from services import paper_pdf as pdf
from services.audit import log_event
from services.auth import actor_label, require
from services.question_bank import eligible_for_paper
from utils import constants as C

router = APIRouter(prefix="/api/exams", tags=["papers"])
can_generate = require("papers.generate")


# ---------- helpers ----------

def _exam(db: Session, exam_id: int) -> Exam:
    exam = db.scalar(select(Exam).where(Exam.id == exam_id).options(
        selectinload(Exam.centres),
        selectinload(Exam.paper).selectinload(Paper.items),
        selectinload(Exam.paper).selectinload(Paper.variants).selectinload(PaperVariant.centre),
    ))
    if exam is None:
        raise HTTPException(404, f"Exam {exam_id} not found.")
    return exam


def _paper(exam: Exam) -> Paper:
    if exam.paper is None or not exam.paper.items:
        raise HTTPException(404, "No paper has been generated for this exam yet.")
    return exam.paper


def _check_topic_order(db: Session, topic_order: list[int]) -> list[int]:
    all_ids = set(db.scalars(select(Topic.id)))
    if len(topic_order) != len(set(topic_order)) or set(topic_order) != all_ids or len(all_ids) != C.TOTAL_TOPICS:
        raise HTTPException(422, f"List all {C.TOTAL_TOPICS} topics exactly once. Every paper has "
                                 f"{C.QUESTIONS_PER_TOPIC_IN_PAPER} questions from each topic; "
                                 "you choose the order of the sections.")
    return list(topic_order)


def _centres(db: Session, ids: list[int]) -> list[Centre]:
    if len(ids) != len(set(ids)):
        raise HTTPException(422, "A centre is listed twice.")
    centres = list(db.scalars(select(Centre).where(Centre.id.in_(ids))))
    if len(centres) != len(ids):
        raise HTTPException(422, "One or more centres do not exist.")
    return centres


def _future(dt: datetime) -> datetime:
    if dt <= datetime.now(timezone.utc):
        raise HTTPException(422, "The exam date must be in the future.")
    return dt


def _ensure_editable(exam: Exam) -> None:
    if exam.paper is not None and exam.paper.status != "draft":
        raise HTTPException(409, "The paper is locked (finalised or in approval). Reopen it before changing the exam.")


def _brief(c: Centre) -> CentreBrief:
    return CentreBrief(id=c.id, code=c.code, name=c.name, city=c.city, state=c.state, region=c.region, mode=c.mode)


def _summary(p: Paper) -> PaperSummary:
    return PaperSummary(id=p.id, code=p.code, status=p.status, version=p.version, sha256=p.sha256,
                        questions=len(p.items), variants=len(p.variants), generated_by=p.generated_by,
                        generated_at=p.generated_at, finalised_at=p.finalised_at, approved_at=p.approved_at)


def _exam_out(e: Exam) -> ExamOut:
    modes = Counter(c.mode for c in e.centres)
    return ExamOut(
        id=e.id, code=e.code, name=e.name, exam_date=e.exam_date, duration_minutes=e.duration_minutes,
        instructions=e.instructions, topic_order=list(e.topic_order), centre_ids=[c.id for c in e.centres],
        centres=len(e.centres), online=modes["online"], offline=modes["offline"], created_by=e.created_by,
        created_at=e.created_at, updated_at=e.updated_at,
        paper=_summary(e.paper) if e.paper is not None and e.paper.items else None,
    )


def _paper_out(db: Session, exam: Exam) -> PaperOut:
    p = _paper(exam)
    topics = {t.id: t for t in db.scalars(select(Topic))}
    items = [{
        "position": it.position, "question_id": it.question_id, "code": it.snapshot["code"],
        "text": it.snapshot["text"], "options": it.snapshot["options"],
        "correct_index": it.snapshot["correct_index"], "explanation": it.snapshot["explanation"],
        "difficulty": it.difficulty, "topic": it.snapshot["topic"], "setter": it.snapshot["setter"],
    } for it in sorted(p.items, key=lambda it: it.position)]
    return PaperOut(**_summary(p).model_dump(), exam_id=exam.id, items=items,
                    validation=gen.validate_paper(db, p, exam), distribution=gen.distribution(p, exam, topics))


def _instructions(exam: Exam) -> list[str]:
    lines = [ln.strip() for ln in exam.instructions.splitlines() if ln.strip()]
    return lines or pdf.DEFAULT_INSTRUCTIONS


def _pdf_response(content: bytes, filename: str) -> Response:
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})


def _header(exam: Exam, paper_id: str, *, centre: Centre | None = None, copy_label: str = "",
            draft: bool = False) -> pdf.Header:
    return pdf.Header(exam_name=exam.name, exam_id=exam.code, paper_id=paper_id, exam_date=exam.exam_date,
                      duration_minutes=exam.duration_minutes,
                      centre=f"{centre.code} · {centre.name}" if centre else "", copy_label=copy_label,
                      draft=draft)


def _section_title(index: int, topic_name: str, first: int, last: int) -> str:
    return f"Section {index} · {topic_name} (Questions {first}–{last})"


# ---------- configuration ----------

@router.get("/setup", response_model=ExamSetup)
def setup(db: Session = Depends(get_db), _user: User = Depends(can_generate)) -> ExamSetup:
    """Everything the configuration form needs: rules, topics with their eligible pool, centres."""
    pool = db.execute(eligible_for_paper(select(Question.topic_id, Question.difficulty, Question.setter_id))).all()
    by_topic: dict[int, Counter] = defaultdict(Counter)
    setters: dict[int, set] = defaultdict(set)
    for topic_id, diff, setter_id in pool:
        by_topic[topic_id][diff] += 1
        setters[topic_id].add(setter_id)
    topics = [TopicSetup(id=t.id, code=t.code, name=t.name, eligible=sum(by_topic[t.id].values()),
                         easy=by_topic[t.id]["easy"], medium=by_topic[t.id]["medium"], hard=by_topic[t.id]["hard"],
                         setters=len(setters[t.id]))
              for t in db.scalars(select(Topic).order_by(Topic.id))]
    return ExamSetup(
        rules=Rules(questions=C.QUESTIONS_PER_PAPER, topics=C.TOTAL_TOPICS, per_topic=C.QUESTIONS_PER_TOPIC_IN_PAPER,
                    per_difficulty=gen.PER_DIFFICULTY, max_per_setter=C.MAX_QUESTIONS_PER_SETTER_IN_PAPER),
        topics=topics,
        centres=[_brief(c) for c in db.scalars(select(Centre).order_by(Centre.code))],
        default_instructions=pdf.DEFAULT_INSTRUCTIONS,
    )


@router.get("", response_model=list[ExamOut])
def list_exams(db: Session = Depends(get_db), _user: User = Depends(can_generate)) -> list[ExamOut]:
    exams = db.scalars(select(Exam).order_by(Exam.exam_date.desc()).options(
        selectinload(Exam.centres), selectinload(Exam.paper).selectinload(Paper.items),
        selectinload(Exam.paper).selectinload(Paper.variants)))
    return [_exam_out(e) for e in exams]


@router.post("", response_model=ExamOut, status_code=201)
def create_exam(data: ExamCreate, db: Session = Depends(get_db), user: User = Depends(can_generate)) -> ExamOut:
    with transaction(db):
        exam_date = _future(data.exam_date)
        code, _ = gen.next_codes(db, exam_date.year)
        exam = Exam(code=code, name=data.name, exam_date=exam_date, duration_minutes=data.duration_minutes,
                    instructions=data.instructions, topic_order=_check_topic_order(db, data.topic_order),
                    created_by=actor_label(user), created_at=gen.now())
        exam.centres = _centres(db, data.centre_ids)
        db.add(exam)
        db.flush()
        log_event(db, category="paper", action="Exam created", actor=actor_label(user), target=exam.code,
                  details={"name": exam.name, "centres": len(exam.centres)}, commit=False)
    return _exam_out(_exam(db, exam.id))


@router.get("/{exam_id}", response_model=ExamOut)
def get_exam(exam_id: int, db: Session = Depends(get_db), _user: User = Depends(can_generate)) -> ExamOut:
    return _exam_out(_exam(db, exam_id))


@router.patch("/{exam_id}", response_model=ExamOut)
def update_exam(exam_id: int, data: ExamUpdate, db: Session = Depends(get_db),
                user: User = Depends(can_generate)) -> ExamOut:
    exam = _exam(db, exam_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        raise HTTPException(422, "Nothing to update.")
    with transaction(db):
        _ensure_editable(exam)
        if "exam_date" in changes:
            exam.exam_date = _future(changes["exam_date"])
        for key in ("name", "duration_minutes", "instructions"):
            if key in changes:
                setattr(exam, key, changes[key])
        if "topic_order" in changes:
            exam.topic_order = _check_topic_order(db, changes["topic_order"])
            if exam.paper is not None and exam.paper.items:
                gen.renumber(exam.paper, exam.topic_order)
        if "centre_ids" in changes:
            exam.centres = _centres(db, changes["centre_ids"])
        if exam.paper is not None:
            exam.paper.title, exam.paper.exam_date = exam.name, exam.exam_date
        exam.updated_at = gen.now()
        log_event(db, category="paper", action="Exam updated", actor=actor_label(user), target=exam.code,
                  details={"fields": sorted(changes)}, commit=False)
    return _exam_out(_exam(db, exam_id))


@router.delete("/{exam_id}", status_code=204)
def delete_exam(exam_id: int, db: Session = Depends(get_db), user: User = Depends(can_generate)) -> Response:
    exam = _exam(db, exam_id)
    with transaction(db):
        _ensure_editable(exam)
        if exam.paper is not None and exam.paper.rounds:
            raise HTTPException(409, "This exam's paper has trustee approval history, which is kept as a record. "
                                     "It can't be deleted.")
        if exam.paper is not None:
            db.delete(exam.paper)
        db.delete(exam)
        log_event(db, category="paper", action="Exam deleted", actor=actor_label(user), target=exam.code,
                  severity="warning", commit=False)
    return Response(status_code=204)


# ---------- generation, preview, replacement ----------

@router.post("/{exam_id}/paper/generate", response_model=PaperOut)
def generate_paper(exam_id: int, db: Session = Depends(get_db), user: User = Depends(can_generate)) -> PaperOut:
    exam = _exam(db, exam_id)
    with transaction(db):
        regenerating = exam.paper is not None and bool(exam.paper.items)
        paper = gen.generate(db, exam, actor_label(user))
        log_event(db, category="paper", action="Paper regenerated" if regenerating else "Paper generated",
                  actor=actor_label(user), target=paper.code,
                  details={"exam": exam.code, "version": paper.version, "questions": len(paper.items)}, commit=False)
    return _paper_out(db, _exam(db, exam_id))


@router.get("/{exam_id}/paper", response_model=PaperOut)
def get_paper(exam_id: int, db: Session = Depends(get_db), _user: User = Depends(can_generate)) -> PaperOut:
    return _paper_out(db, _exam(db, exam_id))


@router.get("/{exam_id}/paper/items/{position}/candidates", response_model=list[Candidate])
def candidates(exam_id: int, position: int, db: Session = Depends(get_db),
               _user: User = Depends(can_generate)) -> list[Candidate]:
    paper = _paper(_exam(db, exam_id))
    item = next((it for it in paper.items if it.position == position), None)
    if item is None:
        raise HTTPException(404, f"No question at position {position}.")
    in_paper = Counter(it.setter_id for it in paper.items if it is not item)
    return [Candidate(question_id=q.id, code=q.code, text=q.text, options=list(q.options),
                      correct_index=q.correct_index, difficulty=q.difficulty,
                      setter=Ref(id=q.setter.id, code=q.setter.code, name=q.setter.name),
                      setter_in_paper=in_paper[q.setter_id])
            for q in gen.replacement_candidates(db, paper, item)]


@router.post("/{exam_id}/paper/items/{position}/replace", response_model=ReplaceResult)
def replace(exam_id: int, position: int, data: ReplaceRequest, db: Session = Depends(get_db),
            user: User = Depends(can_generate)) -> ReplaceResult:
    exam = _exam(db, exam_id)
    with transaction(db):
        paper = _paper(exam)
        old, new = gen.replace_item(db, paper, exam, position, data.question_id)
        log_event(db, category="paper", action="Question replaced", actor=actor_label(user), target=paper.code,
                  details={"position": position, "removed": old, "added": new}, commit=False)
    return ReplaceResult(replaced=old, with_code=new, paper=_paper_out(db, _exam(db, exam_id)))


# ---------- finalise: lock the paper and create centre variants ----------

@router.post("/{exam_id}/paper/finalise", response_model=PaperOut)
def finalise(exam_id: int, db: Session = Depends(get_db), user: User = Depends(can_generate)) -> PaperOut:
    exam = _exam(db, exam_id)
    with transaction(db):
        paper = _paper(exam)
        if paper.status != "draft":
            raise HTTPException(409, "This paper is already finalised.")
        report = gen.validate_paper(db, paper, exam)
        if not report["valid"]:
            failed = "; ".join(c["detail"] for c in report["checks"] if not c["ok"])
            raise HTTPException(409, f"The paper fails validation, so it can't be finalised: {failed}")
        if not exam.centres:
            raise HTTPException(422, "Select at least one examination centre first.")

        paper.sha256 = gen.paper_hash(paper, exam)
        orders = dna.build_orders(gen.sections(paper, exam), len(exam.centres), paper.sha256)
        for i, (centre, (order, fp)) in enumerate(zip(exam.centres, orders), start=1):
            code = f"{paper.code}-V{i:03d}"
            mapping = {"paper": paper.code, "paper_sha256": paper.sha256, "variant": code,
                       "centre": centre.code, "order": order}
            nonce, ciphertext, kid = dna.encrypt_mapping(mapping, dna.associated_data(paper.code, code, centre.code))
            variant = PaperVariant(code=code, centre_id=centre.id, fingerprint=fp, created_at=gen.now())
            variant.dna = PaperDNA(key_id=kid, nonce=nonce, ciphertext=ciphertext, created_at=gen.now())
            paper.variants.append(variant)
        paper.status, paper.finalised_at = "finalised", gen.now()
        db.flush()
        # Phase 9: record this version and its variants in the append-only Paper DNA registry, so a leaked
        # copy stays traceable even if the paper is later reopened and regenerated.
        dna_registry.register_paper(db, paper, exam)
        log_event(db, category="paper", action="Paper finalised", actor=actor_label(user), target=paper.code,
                  details={"exam": exam.code, "sha256": paper.sha256, "variants": len(exam.centres)}, commit=False)
    return _paper_out(db, _exam(db, exam_id))


@router.post("/{exam_id}/paper/reopen", response_model=PaperOut)
def reopen(exam_id: int, db: Session = Depends(get_db), user: User = Depends(can_generate)) -> PaperOut:
    exam = _exam(db, exam_id)
    with transaction(db):
        paper = _paper(exam)
        if paper.status not in ("finalised", "rejected"):
            raise HTTPException(409, "Only a finalised or rejected paper can be reopened. Withdraw an open "
                                     "approval round first; an approved paper can't be reopened.")
        removed = len(paper.variants)
        paper.variants.clear()
        paper.status, paper.sha256, paper.finalised_at = "draft", None, None
        log_event(db, category="paper", action="Paper reopened", actor=actor_label(user), target=paper.code,
                  severity="warning", details={"variants_discarded": removed}, commit=False)
    return _paper_out(db, _exam(db, exam_id))


@router.get("/{exam_id}/paper/variants", response_model=list[VariantOut])
def variants(exam_id: int, db: Session = Depends(get_db), _user: User = Depends(can_generate)) -> list[VariantOut]:
    paper = _paper(_exam(db, exam_id))
    return [VariantOut(code=v.code, centre=_brief(v.centre), fingerprint=v.fingerprint, created_at=v.created_at)
            for v in paper.variants]


# ---------- PDF export ----------

def _master_sections(exam: Exam, paper: Paper, topics: dict[int, Topic]) -> list[pdf.PaperSection]:
    out: list[pdf.PaperSection] = []
    for i, positions in enumerate(gen.sections(paper, exam), start=1):
        items = {it.position: it for it in paper.items}
        first = items[positions[0]]
        sec = pdf.PaperSection(_section_title(i, topics[first.topic_id].name, positions[0], positions[-1]))
        sec.questions = [pdf.PaperQuestionView(p, items[p].snapshot["text"], list(items[p].snapshot["options"]))
                         for p in positions]
        out.append(sec)
    return out


def _variant(db: Session, paper: Paper, code: str) -> tuple[PaperVariant, dict]:
    v = next((v for v in paper.variants if v.code == code), None)
    if v is None:
        raise HTTPException(404, f"Variant {code} not found for this paper.")
    dna_row = db.scalar(select(PaperDNA).where(PaperDNA.variant_id == v.id))
    try:
        mapping = dna.decrypt_mapping(dna_row.nonce, dna_row.ciphertext,
                                      dna.associated_data(paper.code, v.code, v.centre.code))
    except Exception as exc:  # noqa: BLE001  (wrong key, tampered or moved ciphertext)
        raise HTTPException(500, "The Paper DNA for this variant could not be decrypted — the key is "
                                 "missing or the record was altered.") from exc
    return v, mapping


@router.get("/{exam_id}/paper/pdf")
def master_pdf(exam_id: int, db: Session = Depends(get_db), user: User = Depends(can_generate)) -> Response:
    exam = _exam(db, exam_id)
    paper = _paper(exam)
    topics = {t.id: t for t in db.scalars(select(Topic))}
    content = pdf.question_paper_pdf(
        _header(exam, paper.code, copy_label="MASTER COPY - NOT FOR CANDIDATES", draft=paper.status == "draft"),
        _master_sections(exam, paper, topics), _instructions(exam))
    log_event(db, category="paper", action="Question paper exported", actor=actor_label(user), target=paper.code,
              details={"copy": "master", "status": paper.status})
    return _pdf_response(content, f"{paper.code}-master.pdf")


@router.get("/{exam_id}/paper/answer-key.pdf")
def master_key(exam_id: int, db: Session = Depends(get_db), user: User = Depends(can_generate)) -> Response:
    exam = _exam(db, exam_id)
    paper = _paper(exam)
    rows = [pdf.KeyRow(it.position, pdf.LETTERS[it.snapshot["correct_index"]],
                       it.snapshot["options"][it.snapshot["correct_index"]], it.snapshot["topic"]["code"],
                       it.snapshot["code"], it.snapshot["explanation"])
            for it in sorted(paper.items, key=lambda it: it.position)]
    content = pdf.answer_key_pdf(
        _header(exam, paper.code, copy_label="MASTER ANSWER KEY", draft=paper.status == "draft"), rows,
        explanations=True)
    log_event(db, category="paper", action="Answer key exported", actor=actor_label(user), target=paper.code,
              severity="warning", details={"copy": "master"})
    return _pdf_response(content, f"{paper.code}-answer-key.pdf")


@router.get("/{exam_id}/paper/variants/{code}/pdf")
def variant_pdf(exam_id: int, code: str, db: Session = Depends(get_db),
                user: User = Depends(can_generate)) -> Response:
    exam = _exam(db, exam_id)
    paper = _paper(exam)
    v, mapping = _variant(db, paper, code)
    items = {it.position: it for it in paper.items}
    topics = {t.id: t for t in db.scalars(select(Topic))}
    sections: list[pdf.PaperSection] = []
    current_topic = None
    for n, (pos, perm) in enumerate(mapping["order"], start=1):
        it = items[pos]
        if it.topic_id != current_topic:
            current_topic = it.topic_id
            sections.append(pdf.PaperSection(topics[it.topic_id].name))
        opts = it.snapshot["options"]
        sections[-1].questions.append(pdf.PaperQuestionView(n, it.snapshot["text"], [opts[k] for k in perm]))
    for i, s in enumerate(sections, start=1):
        s.title = _section_title(i, s.title, s.questions[0].number, s.questions[-1].number)
    content = pdf.question_paper_pdf(_header(exam, v.code, centre=v.centre), sections, _instructions(exam))
    log_event(db, category="paper", action="Question paper exported", actor=actor_label(user), target=v.code,
              details={"copy": "centre", "centre": v.centre.code})
    return _pdf_response(content, f"{v.code}.pdf")


@router.get("/{exam_id}/paper/variants/{code}/answer-key.pdf")
def variant_key(exam_id: int, code: str, db: Session = Depends(get_db),
                user: User = Depends(can_generate)) -> Response:
    exam = _exam(db, exam_id)
    paper = _paper(exam)
    v, mapping = _variant(db, paper, code)
    items = {it.position: it for it in paper.items}
    rows = []
    for n, (pos, perm) in enumerate(mapping["order"], start=1):
        snap = items[pos].snapshot
        k = dna.variant_correct_index(snap["correct_index"], perm)
        rows.append(pdf.KeyRow(n, pdf.LETTERS[k], snap["options"][snap["correct_index"]], snap["topic"]["code"],
                               f"Master Q{pos} · {snap['code']}"))
    content = pdf.answer_key_pdf(_header(exam, v.code, centre=v.centre, copy_label="CENTRE ANSWER KEY"), rows,
                                 explanations=False)
    log_event(db, category="paper", action="Answer key exported", actor=actor_label(user), target=v.code,
              severity="warning", details={"copy": "centre", "centre": v.centre.code})
    return _pdf_response(content, f"{v.code}-answer-key.pdf")

