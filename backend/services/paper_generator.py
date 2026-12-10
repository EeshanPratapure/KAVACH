"""Intelligent paper generator (Phase 5).

Rules (utils/constants.py): exactly 90 questions; exactly 9 from each of the 10 topics; difficulty
balanced as 3 easy + 3 medium + 3 hard per topic (30/30/30 overall); at most 6 questions from any
one setter; no question or identical question text twice; only APPROVED questions that are not
flagged as duplicates (services/question_bank.eligible_for_paper).

How selection works
1. Build the pool from eligible questions and keep one question per identical text (content hash).
2. Each (topic, difficulty) "cell" needs 3 questions. Deciding how many each setter contributes to
   each cell without anyone exceeding 6 is a maximum-flow problem:
       source -> cell (capacity 3) -> setter (questions that setter has in the cell) -> sink (6).
   If the maximum flow is 90, a valid paper exists and the flow says how to build it; if it is
   smaller, no valid paper exists and the unfilled cells explain why. Edge order is shuffled so every
   generation can produce a different paper.
3. Pick the actual questions at random inside each (cell, setter) allocation.
The whole paper is validated again afterwards from the saved rows (validate_paper), never trusted.
"""

import secrets
from collections import Counter, defaultdict
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from models import Exam, Paper, PaperQuestion, Question, Setter, Topic
from services.question_bank import eligible_for_paper
from utils import constants as C
from utils.hashing import canonical_json, sha256_hex

PER_DIFFICULTY = C.QUESTIONS_PER_TOPIC_IN_PAPER // len(C.DIFFICULTIES)  # 3
DIFF_RANK = {d: i for i, d in enumerate(C.DIFFICULTIES)}


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; they were stored as UTC."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


class Shortage(HTTPException):
    """Raised when no rule-compliant paper can be built. Nothing is saved."""

    def __init__(self, message: str, shortages: list[dict]):
        super().__init__(409, {"message": message, "shortages": shortages})


# ---------- pool ----------

def load_pool(db: Session, topic_ids: list[int]) -> list[Question]:
    stmt = eligible_for_paper(select(Question)).where(Question.topic_id.in_(topic_ids))
    return list(db.scalars(stmt.options(selectinload(Question.topic), selectinload(Question.setter))))


def dedupe(pool: list[Question], rng) -> list[Question]:
    """Keep one question per identical normalised text, chosen at random."""
    groups: dict[str, list[Question]] = defaultdict(list)
    for q in pool:
        groups[q.content_hash].append(q)
    return [rng.choice(qs) for qs in groups.values()]


# ---------- allocation (max flow) ----------

def allocate(
    counts: dict[tuple, dict[int, int]], per_cell: int, setter_cap: int, rng
) -> dict[tuple, dict[int, int]]:
    """counts[cell][setter_id] = questions available. Returns flow[cell][setter_id] = questions to
    take. Simple augmenting-path max flow; the graph is tiny (30 cells x 40 setters)."""
    S, T = ("S",), ("T",)
    cap: dict = defaultdict(lambda: defaultdict(int))
    adj: dict = defaultdict(list)

    def edge(u, v, c):
        if v not in cap[u] and u not in cap[v]:
            adj[u].append(v)
            adj[v].append(u)
        cap[u][v] += c

    cells = list(counts)
    rng.shuffle(cells)
    setters = sorted({s for per in counts.values() for s in per})
    for cell in cells:
        edge(S, ("c", cell), per_cell)
        owners = list(counts[cell].items())
        rng.shuffle(owners)
        for setter_id, n in owners:
            if n > 0:
                edge(("c", cell), ("s", setter_id), n)
    for setter_id in setters:
        edge(("s", setter_id), T, setter_cap)
    for u in adj:
        rng.shuffle(adj[u])

    def augment() -> bool:
        parent = {S: None}
        stack = [S]
        while stack:
            u = stack.pop()
            if u == T:
                break
            for v in adj[u]:
                if v not in parent and cap[u][v] > 0:
                    parent[v] = u
                    stack.append(v)
        if T not in parent:
            return False
        v = T
        while parent[v] is not None:
            u = parent[v]
            cap[u][v] -= 1
            cap[v][u] += 1
            v = u
        return True

    while augment():
        pass

    flow: dict[tuple, dict[int, int]] = {}
    for cell in counts:
        flow[cell] = {}
        for setter_id, n in counts[cell].items():
            used = n - cap[("c", cell)][("s", setter_id)]
            if used > 0:
                flow[cell][setter_id] = used
    return flow


# ---------- generation ----------

def select_questions(db: Session, topic_ids: list[int], rng=None) -> list[Question]:
    """Return 90 rule-compliant questions or raise Shortage explaining why that's impossible."""
    rng = rng or secrets.SystemRandom()
    topics = {t.id: t for t in db.scalars(select(Topic).where(Topic.id.in_(topic_ids)))}
    pool = dedupe(load_pool(db, topic_ids), rng)

    by_cell: dict[tuple, dict[int, list[Question]]] = defaultdict(lambda: defaultdict(list))
    for q in pool:
        by_cell[(q.topic_id, q.difficulty)][q.setter_id].append(q)

    # 1) Plain availability: every (topic, difficulty) needs at least 3 eligible questions.
    shortages = []
    for tid in topic_ids:
        for diff in C.DIFFICULTIES:
            have = sum(len(v) for v in by_cell[(tid, diff)].values())
            if have < PER_DIFFICULTY:
                shortages.append({
                    "topic": topics[tid].code, "topic_name": topics[tid].name, "difficulty": diff,
                    "available": have, "needed": PER_DIFFICULTY,
                    "reason": f"{topics[tid].name} has only {have} approved {diff} question"
                              f"{'' if have == 1 else 's'} (needs {PER_DIFFICULTY}).",
                })
    if shortages:
        raise Shortage(
            "Not enough approved questions to build a valid paper. Approve more questions for the "
            "topics below, then generate again. No paper was saved.", shortages)

    # 2) The 6-per-setter limit: solve the allocation as a maximum flow.
    counts = {cell: {s: len(qs) for s, qs in per.items()} for cell, per in by_cell.items()
              if cell[0] in topics}
    flow = allocate(counts, PER_DIFFICULTY, C.MAX_QUESTIONS_PER_SETTER_IN_PAPER, rng)
    filled = sum(sum(per.values()) for per in flow.values())
    if filled < C.QUESTIONS_PER_PAPER:
        setter_codes = dict(db.execute(select(Setter.id, Setter.code)).all())
        for (tid, diff), per in flow.items():
            got = sum(per.values())
            if got < PER_DIFFICULTY:
                owners = sorted(setter_codes[s] for s in counts[(tid, diff)])
                shortages.append({
                    "topic": topics[tid].code, "topic_name": topics[tid].name, "difficulty": diff,
                    "available": sum(counts[(tid, diff)].values()), "needed": PER_DIFFICULTY,
                    "reason": f"{topics[tid].name} ({diff}): its approved questions come only from "
                              f"{', '.join(owners)}, who can't contribute more without passing "
                              f"{C.MAX_QUESTIONS_PER_SETTER_IN_PAPER} questions each.",
                })
        raise Shortage(
            f"The questions available can't satisfy the limit of {C.MAX_QUESTIONS_PER_SETTER_IN_PAPER} "
            "questions per setter. Approve questions from more setters in the topics below. "
            "No paper was saved.", shortages)

    chosen: list[Question] = []
    for cell, per in flow.items():
        for setter_id, n in per.items():
            chosen.extend(rng.sample(by_cell[cell][setter_id], n))
    return chosen


def snapshot(q: Question) -> dict:
    return {
        "code": q.code,
        "text": q.text,
        "options": list(q.options),
        "correct_index": q.correct_index,
        "explanation": q.explanation or "",
        "difficulty": q.difficulty,
        "topic": {"id": q.topic.id, "code": q.topic.code, "name": q.topic.name},
        "setter": {"id": q.setter.id, "code": q.setter.code, "name": q.setter.name},
    }


def item_for(q: Question) -> PaperQuestion:
    return PaperQuestion(
        question_id=q.id, position=0, topic_id=q.topic_id, setter_id=q.setter_id,
        difficulty=q.difficulty, content_hash=q.content_hash, snapshot=snapshot(q),
    )


def renumber(paper: Paper, topic_order: list[int]) -> None:
    """Master order: topic sections in the exam's order; easy -> medium -> hard inside a section."""
    rank = {tid: i for i, tid in enumerate(topic_order)}
    items = sorted(paper.items, key=lambda it: (rank.get(it.topic_id, 99), DIFF_RANK.get(it.difficulty, 9),
                                                 it.snapshot["code"]))
    for i, it in enumerate(items, start=1):
        it.position = i
    paper.items.sort(key=lambda it: it.position)


def next_codes(db: Session, year: int) -> tuple[str, str]:
    existing = db.scalars(select(Exam.code).where(Exam.code.like(f"EX-{year}-%"))).all()
    n = max((int(c.rsplit("-", 1)[1]) for c in existing if c.rsplit("-", 1)[1].isdigit()), default=0) + 1
    return f"EX-{year}-{n:03d}", f"KVP-{year}-{n:03d}"


def generate(db: Session, exam: Exam, actor: str, rng=None) -> Paper:
    """Create or regenerate the exam's draft paper. Caller commits (one transaction)."""
    paper = exam.paper
    if paper is not None and paper.status != "draft":
        raise HTTPException(409, "This paper is finalised. Reopen it before generating a new one.")
    chosen = select_questions(db, exam.topic_order, rng)  # raises Shortage before anything changes

    if paper is None:
        paper = Paper(code=exam.code.replace("EX-", "KVP-"), title=exam.name, exam_date=exam.exam_date,
                      version=1, exam_id=exam.id)
        db.add(paper)
        exam.paper = paper
    else:
        paper.items.clear()
        db.flush()  # delete old rows first so re-picking a question can't hit the unique constraint
        paper.version += 1
    paper.title, paper.exam_date = exam.name, exam.exam_date
    paper.items.extend(item_for(q) for q in chosen)
    renumber(paper, exam.topic_order)
    paper.generated_by, paper.generated_at, paper.sha256 = actor, now(), None
    db.flush()

    report = validate_paper(db, paper, exam)
    if not report["valid"]:  # defensive: should never happen, but never save an invalid paper
        failed = "; ".join(c["detail"] for c in report["checks"] if not c["ok"])
        raise HTTPException(500, f"Generated paper failed validation and was not saved: {failed}")
    return paper


# ---------- validation ----------

def validate_paper(db: Session, paper: Paper, exam: Exam) -> dict:
    """Re-check every rule from the saved rows. Returns {"valid": bool, "checks": [...]}."""
    items = list(paper.items)
    topics = {t.id: t for t in db.scalars(select(Topic))}
    checks = []

    def check(key, label, ok, detail):
        checks.append({"key": key, "label": label, "ok": bool(ok), "detail": detail})

    n = len(items)
    check("count", f"Exactly {C.QUESTIONS_PER_PAPER} questions", n == C.QUESTIONS_PER_PAPER,
          f"{n} questions in the paper.")

    per_topic = Counter(it.topic_id for it in items)
    wrong = [f"{topics[t].code}: {per_topic.get(t, 0)}" for t in exam.topic_order
             if per_topic.get(t, 0) != C.QUESTIONS_PER_TOPIC_IN_PAPER]
    extra = [t for t in per_topic if t not in exam.topic_order]
    check("topics", f"{C.QUESTIONS_PER_TOPIC_IN_PAPER} from each of the {len(exam.topic_order)} topics",
          not wrong and not extra and len(exam.topic_order) == C.TOTAL_TOPICS,
          "Every topic has 9 questions." if not wrong and not extra else
          "Wrong counts — " + ", ".join(wrong + [f"unexpected topic {t}" for t in extra]))

    per_setter = Counter(it.setter_id for it in items)
    top_setter, top_n = (per_setter.most_common(1) or [(None, 0)])[0]
    over = [s for s, c in per_setter.items() if c > C.MAX_QUESTIONS_PER_SETTER_IN_PAPER]
    top_code = items and next((it.snapshot["setter"]["code"] for it in items if it.setter_id == top_setter), "—")
    check("setters", f"At most {C.MAX_QUESTIONS_PER_SETTER_IN_PAPER} questions per setter", not over,
          f"{len(per_setter)} setters; the most from one setter is {top_n} ({top_code})." if not over else
          f"{len(over)} setter(s) over the limit (highest {top_n}).")

    cell = Counter((it.topic_id, it.difficulty) for it in items)
    unbalanced = [f"{topics[t].code} {d}: {cell.get((t, d), 0)}" for t in exam.topic_order
                  for d in C.DIFFICULTIES if cell.get((t, d), 0) != PER_DIFFICULTY]
    overall = Counter(it.difficulty for it in items)
    check("difficulty", f"Balanced difficulty ({PER_DIFFICULTY} easy, {PER_DIFFICULTY} medium, "
          f"{PER_DIFFICULTY} hard per topic)", not unbalanced,
          f"{overall['easy']} easy · {overall['medium']} medium · {overall['hard']} hard." if not unbalanced
          else "Unbalanced — " + ", ".join(unbalanced[:6]))

    ids = Counter(it.question_id for it in items)
    hashes = Counter(it.content_hash for it in items)
    dup = sum(c - 1 for c in ids.values() if c > 1) + sum(c - 1 for c in hashes.values() if c > 1)
    check("unique", "No duplicate questions", dup == 0,
          "Every question and question text is unique." if dup == 0 else f"{dup} repeated question(s).")

    bank = {q.id: q for q in db.scalars(select(Question).where(Question.id.in_(list(ids))))}
    stale = [it.snapshot["code"] for it in items
             if (q := bank.get(it.question_id)) is None or q.status != "approved"
             or q.duplicate_status == "suspected"]
    check("approved", "Only approved, non-duplicate questions", not stale,
          "All questions are approved in the bank." if not stale else
          f"No longer approved or now flagged: {', '.join(stale[:8])}. Replace them.")

    broken = [it.snapshot["code"] for it in items
              if len(it.snapshot["options"]) != 4 or not 0 <= it.snapshot["correct_index"] <= 3
              or ((q := bank.get(it.question_id)) is not None and q.status == "approved"
                  and q.options[q.correct_index] != it.snapshot["options"][it.snapshot["correct_index"]])]
    check("answers", "Correct answers preserved", not broken,
          "Every question keeps its four options and its correct answer." if not broken else
          f"Answer mismatch: {', '.join(broken[:8])}.")

    return {"valid": all(c["ok"] for c in checks), "checks": checks}


def distribution(paper: Paper, exam: Exam, topics: dict[int, Topic]) -> dict:
    items = list(paper.items)
    cell = Counter((it.topic_id, it.difficulty) for it in items)
    per_topic = [{
        "topic": {"id": t, "code": topics[t].code, "name": topics[t].name},
        "total": sum(cell[(t, d)] for d in C.DIFFICULTIES),
        **{d: cell[(t, d)] for d in C.DIFFICULTIES},
    } for t in exam.topic_order if t in topics]
    setters: dict[int, dict] = {}
    for it in items:
        s = it.snapshot["setter"]
        setters.setdefault(s["id"], {"setter": s, "count": 0})["count"] += 1
    overall = Counter(it.difficulty for it in items)
    return {
        "topics": per_topic,
        "setters": sorted(setters.values(), key=lambda r: (-r["count"], r["setter"]["code"])),
        "difficulty": {d: overall[d] for d in C.DIFFICULTIES},
    }


# ---------- replacement ----------

def replacement_candidates(db: Session, paper: Paper, item: PaperQuestion, limit: int = 25) -> list[Question]:
    """Questions that can take `item`'s place without breaking any rule: same topic and difficulty,
    eligible, not already in the paper (by id or identical text), and the setter stays within 6."""
    others = [it for it in paper.items if it is not item]
    used_ids = {it.question_id for it in others} | {item.question_id}
    used_hashes = {it.content_hash for it in others}
    per_setter = Counter(it.setter_id for it in others)
    stmt = eligible_for_paper(select(Question)).where(
        Question.topic_id == item.topic_id, Question.difficulty == item.difficulty)
    out = [q for q in db.scalars(stmt.options(selectinload(Question.setter), selectinload(Question.topic)))
           if q.id not in used_ids and q.content_hash not in used_hashes
           and per_setter[q.setter_id] < C.MAX_QUESTIONS_PER_SETTER_IN_PAPER]
    # Prefer setters who are least used in the paper, then shuffle within that.
    rng = secrets.SystemRandom()
    rng.shuffle(out)
    out.sort(key=lambda q: per_setter[q.setter_id])
    return out[:limit] if limit else out


def replace_item(db: Session, paper: Paper, exam: Exam, position: int, question_id: int | None) -> tuple[str, str]:
    if paper.status != "draft":
        raise HTTPException(409, "This paper is finalised. Reopen it before replacing questions.")
    item = next((it for it in paper.items if it.position == position), None)
    if item is None:
        raise HTTPException(404, f"No question at position {position}.")
    candidates = replacement_candidates(db, paper, item, limit=0)
    if not candidates:
        raise HTTPException(409, "No eligible replacement keeps every rule (same topic and difficulty, "
                                 "setter limit, no duplicates).")
    if question_id is None:
        new = candidates[0]
    else:
        new = next((q for q in candidates if q.id == question_id), None)
        if new is None:
            raise HTTPException(422, "That question can't replace this one without breaking a rule "
                                     "(it must be approved, the same topic and difficulty, not already "
                                     "in the paper, and its setter must stay within 6 questions).")
    old_code = item.snapshot["code"]
    item.question_id, item.setter_id, item.content_hash = new.id, new.setter_id, new.content_hash
    item.snapshot = snapshot(new)
    paper.version += 1
    db.flush()
    report = validate_paper(db, paper, exam)
    if not report["valid"]:
        raise HTTPException(500, "Replacement would break a rule; nothing was changed.")
    return old_code, new.code


# ---------- hashing ----------

def paper_hash(paper: Paper, exam: Exam) -> str:
    """SHA-256 of the canonical master paper: the exact content trustees will approve (Phase 6)."""
    body = {
        "exam": {"code": exam.code, "name": exam.name, "date": as_utc(exam.exam_date).isoformat(),
                 "duration_minutes": exam.duration_minutes},
        "paper": paper.code,
        "questions": [{
            "position": it.position, "code": it.snapshot["code"], "text": it.snapshot["text"],
            "options": it.snapshot["options"], "correct_index": it.snapshot["correct_index"],
            "explanation": it.snapshot["explanation"], "topic": it.snapshot["topic"]["code"],
            "difficulty": it.difficulty,
        } for it in sorted(paper.items, key=lambda it: it.position)],
    }
    return sha256_hex(canonical_json(body))


def sections(paper: Paper, exam: Exam) -> list[list[int]]:
    """Master positions grouped by topic section, in the exam's topic order."""
    grouped: dict[int, list[int]] = defaultdict(list)
    for it in sorted(paper.items, key=lambda it: it.position):
        grouped[it.topic_id].append(it.position)
    return [grouped[t] for t in exam.topic_order if grouped.get(t)]
