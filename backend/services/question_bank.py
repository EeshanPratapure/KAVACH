"""Question bank rules: codes, creation, edits, status transitions and paper eligibility."""

import re
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import PaperQuestion, Question, Setter, Topic
from schemas.questions import DuplicateInfo, QuestionCreate, QuestionOut, QuestionUpdate, Ref
from services.duplicates import apply_duplicate_flag, content_hash, find_duplicate

ACTOR = "exam-controller (demo operator)"  # real sign-in arrives in Phase 5

# action -> statuses it may start from, and the status it produces
TRANSITIONS: dict[str, tuple[set[str], str]] = {
    "submit": ({"draft", "rejected"}, "pending"),
    "approve": ({"pending"}, "approved"),
    "reject": ({"draft", "pending", "approved"}, "rejected"),
}


def now() -> datetime:
    return datetime.now(timezone.utc)


def eligible_for_paper(stmt=None):
    """The ONLY query the paper generator (Phase 4) may use: approved, not flagged as duplicate."""
    stmt = stmt if stmt is not None else select(Question)
    return stmt.where(Question.status == "approved", Question.duplicate_status != "suspected")


def get_topic(db: Session, topic_id: int) -> Topic:
    topic = db.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(422, f"Topic {topic_id} does not exist.")
    return topic


def get_setter(db: Session, setter_id: int) -> Setter:
    setter = db.get(Setter, setter_id)
    if setter is None:
        raise HTTPException(422, f"Setter {setter_id} does not exist.")
    return setter


def get_question(db: Session, question_id: int) -> Question:
    q = db.get(Question, question_id)
    if q is None:
        raise HTTPException(404, f"Question {question_id} not found.")
    return q


def next_code(db: Session, topic: Topic) -> str:
    """Next free code in the topic's series, e.g. QA-0301."""
    codes = db.scalars(select(Question.code).where(Question.code.like(f"{topic.code}-%"))).all()
    highest = 0
    for code in codes:
        m = re.fullmatch(rf"{re.escape(topic.code)}-(\d+)", code)
        if m:
            highest = max(highest, int(m.group(1)))
    return f"{topic.code}-{highest + 1:04d}"


def create_question(
    db: Session, data: QuestionCreate, *, source: str | None = None, source_detail: str | None = None
) -> Question:
    topic = get_topic(db, data.topic_id)
    get_setter(db, data.setter_id)
    q = Question(
        code=next_code(db, topic),
        text=data.text,
        subtopic=data.subtopic,
        options=data.options,
        correct_index=data.correct_index,
        explanation=data.explanation,
        difficulty=data.difficulty,
        status=data.status,
        source=source or data.source,
        source_detail=(source_detail if source_detail is not None else data.source_detail),
        content_hash=content_hash(data.text),
        topic_id=data.topic_id,
        setter_id=data.setter_id,
        created_at=now(),
    )
    apply_duplicate_flag(q, find_duplicate(db, data.text, data.options, data.correct_index, data.topic_id))
    db.add(q)
    db.flush()
    return q


def update_question(db: Session, q: Question, data: QuestionUpdate) -> list[str]:
    """Apply edits. Returns a list of notes describing side effects (status resets etc.)."""
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        raise HTTPException(422, "Nothing to update.")
    if "topic_id" in changes:
        get_topic(db, changes["topic_id"])
    if "setter_id" in changes:
        get_setter(db, changes["setter_id"])
    for key, value in changes.items():
        setattr(q, key, value.strip() if isinstance(value, str) else value)
    if "options" in changes and "correct_index" not in changes and not 0 <= q.correct_index <= 3:
        raise HTTPException(422, "correct_index must be 0–3.")

    notes: list[str] = []
    content_changed = bool({"text", "options", "correct_index", "topic_id"} & changes.keys())
    if content_changed:
        q.content_hash = content_hash(q.text)
        apply_duplicate_flag(q, find_duplicate(db, q.text, q.options, q.correct_index, q.topic_id, exclude_id=q.id))
        if q.duplicate_status == "suspected":
            notes.append(f"flagged as possible {q.duplicate_kind} duplicate")
    # An edited approved question must be reviewed again; an edited rejected one becomes a draft.
    if q.status == "approved":
        q.status, q.reviewed_at = "pending", None
        notes.append("approved question edited — returned to review")
    elif q.status == "rejected":
        q.status = "draft"
        notes.append("rejected question edited — now a draft")
    q.updated_at = now()
    db.flush()
    return notes


def review(q: Question, action: str, note: str) -> str | None:
    """Apply one review action. Returns a reason string if the action is not allowed."""
    if action == "clear_duplicate":
        if q.duplicate_status != "suspected":
            return "not flagged as a duplicate"
        q.duplicate_status = "cleared"
        q.updated_at = now()
        if note:
            q.review_note = note
        return None
    allowed_from, target = TRANSITIONS[action]
    if q.status not in allowed_from:
        return f"cannot {action} a question that is {q.status}"
    if action == "approve" and q.duplicate_status == "suspected":
        return "flagged as a possible duplicate — clear or reject it first"
    q.status = target
    if action in ("approve", "reject"):
        q.reviewed_at = now()
    if note:
        q.review_note = note
    return None


def ensure_deletable(db: Session, q: Question) -> None:
    if q.status == "approved":
        raise HTTPException(409, "Approved questions cannot be deleted. Reject it first.")
    used = db.scalar(select(func.count(PaperQuestion.id)).where(PaperQuestion.question_id == q.id))
    if used:
        raise HTTPException(409, "This question is used in a paper and cannot be deleted.")


def to_out(q: Question, dup_codes: dict[int, str] | None = None) -> QuestionOut:
    of_code = None
    if q.duplicate_of_id is not None and dup_codes is not None:
        of_code = dup_codes.get(q.duplicate_of_id)
    return QuestionOut(
        id=q.id,
        code=q.code,
        text=q.text,
        subtopic=q.subtopic or "",
        options=list(q.options),
        correct_index=q.correct_index,
        explanation=q.explanation or "",
        difficulty=q.difficulty,
        status=q.status,
        source=q.source,
        source_detail=q.source_detail or "",
        topic=Ref(id=q.topic.id, code=q.topic.code, name=q.topic.name),
        setter=Ref(id=q.setter.id, code=q.setter.code, name=q.setter.name),
        duplicate=DuplicateInfo(
            status=q.duplicate_status or "none",
            kind=q.duplicate_kind,
            of_id=q.duplicate_of_id,
            of_code=of_code,
            score=q.duplicate_score,
        ),
        review_note=q.review_note or "",
        created_at=q.created_at,
        updated_at=q.updated_at,
        reviewed_at=q.reviewed_at,
    )


def to_out_many(db: Session, questions: list[Question]) -> list[QuestionOut]:
    """Serialise several questions, resolving duplicate-of codes in one query."""
    ids = {q.duplicate_of_id for q in questions if q.duplicate_of_id is not None}
    codes = dict(db.execute(select(Question.id, Question.code).where(Question.id.in_(ids))).all()) if ids else {}
    return [to_out(q, codes) for q in questions]
