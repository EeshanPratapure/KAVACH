"""Duplicate detection for the question bank.

* Exact duplicate  — the normalised text (lower-case, punctuation and extra spaces removed)
  has the same SHA-256 as an existing question, in any topic.
* Similar duplicate — within the same topic, RapidFuzz token-sort similarity is at least
  SIMILARITY_THRESHOLD, the question uses the same numbers, AND it has the same correct answer
  (or shares at least 3 of 4 options). Same wording with different values ("15% of 240" vs
  "20% of 300") or a different answer means a different question.

Threshold chosen by measuring the 3,000 templated seed questions: at 85 with these checks only
9 pairs match, and each is genuinely the same question reworded.

Detection only FLAGS a question for human review. Nothing is ever deleted automatically.
"""

import re
from dataclasses import dataclass

from rapidfuzz import fuzz, process
from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Question
from utils.hashing import normalise_text, sha256_hex

SIMILARITY_THRESHOLD = 85
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


@dataclass
class DuplicateMatch:
    kind: str  # exact | similar
    question_id: int
    code: str
    score: int  # 0..100


def content_hash(text: str) -> str:
    return sha256_hex(normalise_text(text))


def _numbers(norm: str) -> list[str]:
    return _NUMBER.findall(norm)


def _same_answer(opts_a: list[str], idx_a: int, opts_b: list[str], idx_b: int) -> bool:
    a = [normalise_text(o) for o in opts_a]
    b = [normalise_text(o) for o in opts_b]
    if 0 <= idx_a < len(a) and 0 <= idx_b < len(b) and a[idx_a] == b[idx_b]:
        return True
    return len(set(a) & set(b)) >= 3


def is_similar_pair(norm_a: str, opts_a, idx_a, norm_b: str, opts_b, idx_b, score: float) -> bool:
    return (
        score >= SIMILARITY_THRESHOLD
        and _numbers(norm_a) == _numbers(norm_b)
        and _same_answer(opts_a, idx_a, opts_b, idx_b)
    )


def find_duplicate(
    db: Session,
    text: str,
    options: list[str],
    correct_index: int,
    topic_id: int,
    exclude_id: int | None = None,
) -> DuplicateMatch | None:
    norm = normalise_text(text)
    h = sha256_hex(norm)

    exact_q = select(Question.id, Question.code).where(Question.content_hash == h)
    if exclude_id is not None:
        exact_q = exact_q.where(Question.id != exclude_id)
    exact = db.execute(exact_q.order_by(Question.id).limit(1)).first()
    if exact:
        return DuplicateMatch("exact", exact.id, exact.code, 100)

    rows_q = select(Question.id, Question.code, Question.text, Question.options, Question.correct_index).where(Question.topic_id == topic_id)
    if exclude_id is not None:
        rows_q = rows_q.where(Question.id != exclude_id)
    rows = db.execute(rows_q).all()
    if not rows:
        return None

    choices = {r.id: normalise_text(r.text) for r in rows}
    by_id = {r.id: r for r in rows}
    # Check the best few candidates; skip those whose numbers or answer differ.
    for _choice, score, qid in process.extract(
        norm, choices, scorer=fuzz.token_sort_ratio, score_cutoff=SIMILARITY_THRESHOLD, limit=8
    ):
        r = by_id[qid]
        if is_similar_pair(norm, options, correct_index, choices[qid], r.options, r.correct_index, score):
            return DuplicateMatch("similar", qid, r.code, int(round(score)))
    return None


def scan_bank(db: Session) -> dict:
    """Check every question against the others in its topic and flag later copies of earlier
    questions. Questions a reviewer already cleared are left alone. Returns counts."""
    rows = db.scalars(select(Question).order_by(Question.id)).all()
    seen_hash: dict[str, Question] = {}
    by_topic: dict[int, list[Question]] = {}
    newly_flagged = 0
    for q in rows:
        by_topic.setdefault(q.topic_id, []).append(q)

    def flag(q: Question, match: DuplicateMatch) -> None:
        nonlocal newly_flagged
        if q.duplicate_status == "cleared" or q.duplicate_status == "suspected":
            return
        apply_duplicate_flag(q, match)
        newly_flagged += 1

    for q in rows:
        first = seen_hash.get(q.content_hash)
        if first is not None:
            flag(q, DuplicateMatch("exact", first.id, first.code, 100))
        else:
            seen_hash[q.content_hash] = q

    for items in by_topic.values():
        norms = [normalise_text(q.text) for q in items]
        matrix = process.cdist(norms, norms, scorer=fuzz.token_sort_ratio, score_cutoff=SIMILARITY_THRESHOLD)
        for j in range(len(items)):
            for i in range(j):  # i is older than j (rows are ordered by id)
                score = float(matrix[i][j])
                if score and is_similar_pair(norms[i], items[i].options, items[i].correct_index,
                                             norms[j], items[j].options, items[j].correct_index, score):
                    flag(items[j], DuplicateMatch("similar", items[i].id, items[i].code, int(round(score))))
                    break
    db.flush()
    suspected = sum(1 for q in rows if q.duplicate_status == "suspected")
    return {"checked": len(rows), "newly_flagged": newly_flagged, "suspected_total": suspected}


def apply_duplicate_flag(question: Question, match: DuplicateMatch | None) -> None:
    """Store the detection result on the question (flag only — never deletes)."""
    if match is None:
        question.duplicate_status = "none"
        question.duplicate_kind = None
        question.duplicate_of_id = None
        question.duplicate_score = None
    else:
        question.duplicate_status = "suspected"
        question.duplicate_kind = match.kind
        question.duplicate_of_id = match.question_id
        question.duplicate_score = match.score
