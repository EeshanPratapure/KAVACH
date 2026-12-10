"""Phase 5: exam configuration, paper generation rules, replacement, Paper DNA variants, PDFs, access."""

import random
from collections import Counter
from datetime import datetime, timedelta, timezone

import pymupdf
import pytest
from cryptography.exceptions import InvalidTag
from sqlalchemy import select

from database import SessionLocal
from models import AuditLog, Exam, Paper, PaperDNA, PaperVariant, Question, Setter
from services import paper_dna as dna
from services import paper_generator as gen
from utils import constants as C

BASE = "/api/exams"


def future(days: int = 30) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


@pytest.fixture(scope="module")
def setup_data(client):
    r = client.get(f"{BASE}/setup")
    assert r.status_code == 200, r.text
    return r.json()


def make_exam(client, setup_data, centres: int = 4, **overrides) -> dict:
    online = [c["id"] for c in setup_data["centres"] if c["mode"] == "online"][: centres - 1]
    offline = [c["id"] for c in setup_data["centres"] if c["mode"] == "offline"][:1]
    body = {"name": "Test Examination", "exam_date": future(), "duration_minutes": 180,
            "topic_order": [t["id"] for t in setup_data["topics"]], "centre_ids": online + offline} | overrides
    r = client.post(BASE, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def cleanup(client, exam_id: int) -> None:
    p = client.get(f"{BASE}/{exam_id}/paper")
    if p.status_code == 200 and p.json()["status"] == "finalised":
        client.post(f"{BASE}/{exam_id}/paper/reopen")
    client.delete(f"{BASE}/{exam_id}")


@pytest.fixture(scope="module")
def exam(client, setup_data):
    e = make_exam(client, setup_data, name="National Aptitude Test — Module")
    r = client.post(f"{BASE}/{e['id']}/paper/generate")
    assert r.status_code == 200, r.text
    yield e
    cleanup(client, e["id"])


def paper_of(client, exam) -> dict:
    r = client.get(f"{BASE}/{exam['id']}/paper")
    assert r.status_code == 200, r.text
    return r.json()


def pdf_text(content: bytes) -> str:
    """Extracted text with ligatures expanded (the font sets "fi" as one glyph, e.g. in "finish")."""
    doc = pymupdf.open("pdf", content)
    flags = pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES
    return "\n".join(page.get_text(flags=flags) for page in doc)


# ---------- configuration ----------

def test_setup_exposes_rules_topics_and_centres(setup_data):
    assert setup_data["rules"] == {"questions": 90, "topics": 10, "per_topic": 9, "per_difficulty": 3,
                                   "max_per_setter": 6}
    assert len(setup_data["topics"]) == 10
    assert len(setup_data["centres"]) == 500
    assert all(t["easy"] >= 3 and t["medium"] >= 3 and t["hard"] >= 3 for t in setup_data["topics"])


def test_configuration_is_validated(client, setup_data):
    topics = [t["id"] for t in setup_data["topics"]]
    centre = setup_data["centres"][0]["id"]
    good = {"name": "Bad config", "exam_date": future(), "duration_minutes": 120, "topic_order": topics,
            "centre_ids": [centre]}
    assert client.post(BASE, json=good | {"topic_order": topics[:9]}).status_code == 422  # topic missing
    assert client.post(BASE, json=good | {"topic_order": topics[:9] + topics[:1]}).status_code == 422
    assert client.post(BASE, json=good | {"centre_ids": [centre, centre]}).status_code == 422
    assert client.post(BASE, json=good | {"centre_ids": [999999]}).status_code == 422
    assert client.post(BASE, json=good | {"exam_date": future(-1)}).status_code == 422
    assert client.post(BASE, json=good | {"duration_minutes": 10}).status_code == 422
    assert client.post(BASE, json=good | {"centre_ids": []}).status_code == 422


# ---------- generation rules ----------

def test_paper_has_exactly_90_questions_9_per_topic(client, exam):
    paper = paper_of(client, exam)
    assert paper["status"] == "draft" and paper["questions"] == 90 and len(paper["items"]) == 90
    assert [it["position"] for it in paper["items"]] == list(range(1, 91))
    per_topic = Counter(it["topic"]["id"] for it in paper["items"])
    assert sorted(per_topic) == sorted(exam["topic_order"])
    assert set(per_topic.values()) == {9}


def test_no_setter_has_more_than_6(client, exam):
    per_setter = Counter(it["setter"]["id"] for it in paper_of(client, exam)["items"])
    assert max(per_setter.values()) <= C.MAX_QUESTIONS_PER_SETTER_IN_PAPER
    assert sum(per_setter.values()) == 90


def test_difficulty_is_balanced_per_topic(client, exam):
    paper = paper_of(client, exam)
    cells = Counter((it["topic"]["id"], it["difficulty"]) for it in paper["items"])
    assert all(cells[(t, d)] == 3 for t in exam["topic_order"] for d in C.DIFFICULTIES)
    assert paper["distribution"]["difficulty"] == {"easy": 30, "medium": 30, "hard": 30}


def test_no_duplicates_and_only_approved_questions(client, exam):
    items = paper_of(client, exam)["items"]
    ids = [it["question_id"] for it in items]
    assert len(set(ids)) == 90
    with SessionLocal() as db:
        bank = {q.id: q for q in db.scalars(select(Question).where(Question.id.in_(ids)))}
    assert len({bank[i].content_hash for i in ids}) == 90
    assert all(bank[i].status == "approved" and bank[i].duplicate_status != "suspected" for i in ids)


def test_correct_answers_and_explanations_are_preserved(client, exam):
    items = paper_of(client, exam)["items"]
    with SessionLocal() as db:
        bank = {q.id: q for q in db.scalars(select(Question).where(Question.id.in_([i["question_id"] for i in items])))}
    for it in items:
        q = bank[it["question_id"]]
        assert it["options"] == q.options
        assert it["correct_index"] == q.correct_index
        assert it["explanation"] == (q.explanation or "")
        assert it["text"] == q.text


def test_validation_report_passes(client, exam):
    validation = paper_of(client, exam)["validation"]
    assert validation["valid"] is True
    assert {c["key"] for c in validation["checks"]} == {"count", "topics", "setters", "difficulty", "unique",
                                                       "approved", "answers"}
    assert all(c["ok"] for c in validation["checks"])


def test_master_order_follows_topic_order(client, exam):
    items = paper_of(client, exam)["items"]
    for i, topic_id in enumerate(exam["topic_order"]):
        assert {it["topic"]["id"] for it in items[i * 9:(i + 1) * 9]} == {topic_id}
    reversed_order = list(reversed(exam["topic_order"]))
    r = client.patch(f"{BASE}/{exam['id']}", json={"topic_order": reversed_order})
    assert r.status_code == 200, r.text
    items = paper_of(client, exam)["items"]
    assert items[0]["topic"]["id"] == reversed_order[0] and items[-1]["topic"]["id"] == reversed_order[-1]
    assert client.patch(f"{BASE}/{exam['id']}", json={"topic_order": exam["topic_order"]}).status_code == 200


def test_regeneration_gives_a_new_valid_paper(client, exam):
    before = paper_of(client, exam)
    r = client.post(f"{BASE}/{exam['id']}/paper/generate")
    assert r.status_code == 200, r.text
    after = r.json()
    assert after["version"] == before["version"] + 1
    assert after["validation"]["valid"]
    assert {i["question_id"] for i in after["items"]} != {i["question_id"] for i in before["items"]}


# ---------- allocation engine ----------

def test_allocation_finds_a_solution_greedy_could_miss():
    # Setter 1 could fill either cell; setter 2 only cell B. Cap 3 each: the only valid answer is
    # A <- setter 1 and B <- setter 2. Max flow must find it whatever the shuffle.
    counts = {("A", "easy"): {1: 3}, ("B", "easy"): {1: 3, 2: 3}}
    for seed in range(25):
        flow = gen.allocate(counts, 3, 3, random.Random(seed))
        assert flow[("A", "easy")] == {1: 3} and flow[("B", "easy")] == {2: 3}


def test_allocation_reports_setter_cap_shortage():
    counts = {(t, "easy"): {7: 5} for t in "ABC"}  # one setter, 9 needed, cap 6
    flow = gen.allocate(counts, 3, 6, random.Random(1))
    assert sum(sum(v.values()) for v in flow.values()) == 6


def test_shortage_is_explained_and_nothing_is_saved(client, setup_data):
    e = make_exam(client, setup_data, name="Shortage exam", centres=2)
    topic = setup_data["topics"][0]
    with SessionLocal() as db:
        hard = list(db.scalars(select(Question).where(
            Question.topic_id == topic["id"], Question.difficulty == "hard", Question.status == "approved")))
        held = [q.id for q in hard[2:]]
        for q in hard[2:]:
            q.status = "pending"
        db.commit()
    try:
        r = client.post(f"{BASE}/{e['id']}/paper/generate")
        assert r.status_code == 409, r.text
        detail = r.json()["detail"]
        assert "No paper was saved" in detail["message"]
        short = detail["shortages"]
        assert short and short[0]["topic"] == topic["code"] and short[0]["difficulty"] == "hard"
        assert short[0]["available"] == 2 and short[0]["needed"] == 3
        assert client.get(f"{BASE}/{e['id']}/paper").status_code == 404
    finally:
        with SessionLocal() as db:
            for q in db.scalars(select(Question).where(Question.id.in_(held))):
                q.status = "approved"
            db.commit()
        cleanup(client, e["id"])


# ---------- controlled replacement ----------

def test_replacement_candidates_respect_every_rule(client, exam):
    paper = paper_of(client, exam)
    target = paper["items"][0]
    r = client.get(f"{BASE}/{exam['id']}/paper/items/1/candidates")
    assert r.status_code == 200
    cands = r.json()
    assert cands
    in_paper = {it["question_id"] for it in paper["items"]}
    for c in cands:
        assert c["difficulty"] == target["difficulty"]
        assert c["question_id"] not in in_paper
        assert c["setter_in_paper"] < C.MAX_QUESTIONS_PER_SETTER_IN_PAPER


def test_replace_question_keeps_paper_valid(client, exam):
    cand = client.get(f"{BASE}/{exam['id']}/paper/items/5/candidates").json()[0]
    r = client.post(f"{BASE}/{exam['id']}/paper/items/5/replace", json={"question_id": cand["question_id"]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["with_code"] == cand["code"]
    assert body["paper"]["items"][4]["question_id"] == cand["question_id"]
    assert body["paper"]["validation"]["valid"]
    # Automatic pick also stays valid.
    r = client.post(f"{BASE}/{exam['id']}/paper/items/6/replace", json={})
    assert r.status_code == 200 and r.json()["paper"]["validation"]["valid"]


def test_replace_refuses_rule_breaking_questions(client, exam):
    items = paper_of(client, exam)["items"]
    first = items[0]
    other_topic = next(it for it in items if it["topic"]["id"] != first["topic"]["id"])
    url = f"{BASE}/{exam['id']}/paper/items/1/replace"
    assert client.post(url, json={"question_id": items[1]["question_id"]}).status_code == 422  # already in paper
    with SessionLocal() as db:
        wrong_topic = db.scalar(select(Question.id).where(
            Question.topic_id == other_topic["topic"]["id"], Question.status == "approved",
            Question.difficulty == first["difficulty"]).limit(1))
        not_approved = db.scalar(select(Question.id).where(
            Question.topic_id == first["topic"]["id"], Question.status != "approved").limit(1))
        # A setter already at the limit (6) in this paper, writing in the same topic and difficulty.
        per_setter = Counter(it["setter"]["id"] for it in items)
        full = [s for s, n in per_setter.items() if n >= 6 and s != first["setter"]["id"]]
        capped = db.scalar(select(Question.id).where(
            Question.setter_id.in_(full), Question.topic_id == first["topic"]["id"],
            Question.difficulty == first["difficulty"], Question.status == "approved",
            Question.id.notin_([it["question_id"] for it in items])).limit(1)) if full else None
    assert client.post(url, json={"question_id": wrong_topic}).status_code == 422
    if not_approved:
        assert client.post(url, json={"question_id": not_approved}).status_code == 422
    if capped:
        assert client.post(url, json={"question_id": capped}).status_code == 422
    assert paper_of(client, exam)["items"][0]["question_id"] == first["question_id"]


# ---------- PDFs of the draft master ----------

MARKER = "Explanation marker 7f3a: worked solution text"


def _mark_explanation(exam_id: int) -> None:
    """Seed questions have no explanations, so give position 1 one to prove PDFs handle it right."""
    with SessionLocal() as db:
        paper = db.scalar(select(Paper).where(Paper.exam_id == exam_id))
        item = next(it for it in paper.items if it.position == 1)
        item.snapshot = {**item.snapshot, "explanation": MARKER}
        db.commit()


def test_master_pdf_has_no_answers(client, exam):
    _mark_explanation(exam["id"])
    paper = paper_of(client, exam)
    r = client.get(f"{BASE}/{exam['id']}/paper/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")
    text = pdf_text(r.content)
    assert "National Aptitude Test" in text and paper["code"] in text and exam["code"] in text
    assert "Section 1" in text and "Instructions" in text and "DRAFT" in text
    assert "ANSWER KEY" not in text and "Answer" not in text
    assert "marker 7f3a" not in text
    assert paper["items"][0]["explanation"] == MARKER


def test_master_answer_key_matches_paper(client, exam):
    paper = paper_of(client, exam)
    r = client.get(f"{BASE}/{exam['id']}/paper/answer-key.pdf")
    assert r.status_code == 200
    text = pdf_text(r.content)
    assert "RESTRICTED" in text and "marker 7f3a" in " ".join(text.split())
    lines = [ln.strip() for ln in text.splitlines()]
    for it in paper["items"][:15]:
        i = lines.index(it["code"])
        letter = "ABCD"[it["correct_index"]]
        answer = it["options"][it["correct_index"]]
        assert f"{letter} {answer}".split()[:2] == lines[i - 2].split()[:2], (it["code"], lines[i - 4:i])


# ---------- finalise: centre variants with Paper DNA ----------

def test_finalise_creates_one_unique_variant_per_centre(client, exam):
    r = client.post(f"{BASE}/{exam['id']}/paper/finalise")
    assert r.status_code == 200, r.text
    paper = r.json()
    assert paper["status"] == "finalised" and len(paper["sha256"]) == 64
    assert paper["variants"] == exam["centres"] == 4
    variants = client.get(f"{BASE}/{exam['id']}/paper/variants").json()
    assert len({v["code"] for v in variants}) == 4
    assert len({v["fingerprint"] for v in variants}) == 4
    assert {v["centre"]["id"] for v in variants} == set(exam["centre_ids"])
    assert "order" not in str(variants) and "perm" not in str(variants)  # mapping never exposed


def _mappings(exam_id: int) -> list[tuple[PaperVariant, dict]]:
    with SessionLocal() as db:
        paper = db.scalar(select(Paper).where(Paper.exam_id == exam_id))
        out = []
        for v in db.scalars(select(PaperVariant).where(PaperVariant.paper_id == paper.id)):
            row = db.scalar(select(PaperDNA).where(PaperDNA.variant_id == v.id))
            m = dna.decrypt_mapping(row.nonce, row.ciphertext, dna.associated_data(paper.code, v.code, v.centre.code))
            out.append((v, m))
        return out


def test_variants_keep_questions_sections_and_answers(client, exam):
    paper = paper_of(client, exam)
    items = {it["position"]: it for it in paper["items"]}
    orders = []
    for _v, m in _mappings(exam["id"]):
        order = m["order"]
        assert sorted(p for p, _ in order) == list(range(1, 91))  # same 90 questions
        # Sections stay in the exam's topic order; shuffling happens only inside a section.
        assert [items[p]["topic"]["id"] for p, _ in order] == [items[p]["topic"]["id"] for p in range(1, 91)]
        assert Counter(items[p]["difficulty"] for p, _ in order) == Counter(easy=30, medium=30, hard=30)
        for pos, perm in order:
            assert sorted(perm) == [0, 1, 2, 3]
            master = items[pos]
            shown = [master["options"][k] for k in perm]
            k = dna.variant_correct_index(master["correct_index"], perm)
            assert shown[k] == master["options"][master["correct_index"]]  # answer mapping preserved
        orders.append([p for p, _ in order])
        assert any(perm != [0, 1, 2, 3] for _, perm in order)
    assert len({tuple(o) for o in orders}) == len(orders)  # question order differs per centre
    assert any(o != list(range(1, 91)) for o in orders)


def test_paper_dna_is_encrypted_and_bound_to_its_variant(client, exam):
    with SessionLocal() as db:
        paper = db.scalar(select(Paper).where(Paper.exam_id == exam["id"]))
        rows = []
        for v in db.scalars(select(PaperVariant).where(PaperVariant.paper_id == paper.id)):
            rows.append((v.code, v.centre.code, db.scalar(select(PaperDNA).where(PaperDNA.variant_id == v.id))))
    (code_a, centre_a, a), (code_b, centre_b, b) = rows[:2]
    assert a.algorithm == "AES-256-GCM" and len(a.nonce) == 12
    assert b'"order"' not in a.ciphertext and paper.code.encode() not in a.ciphertext
    with pytest.raises(InvalidTag):  # B's ciphertext presented as A's
        dna.decrypt_mapping(b.nonce, b.ciphertext, dna.associated_data(paper.code, code_a, centre_a))
    tampered = bytes([a.ciphertext[0] ^ 1]) + a.ciphertext[1:]
    with pytest.raises(InvalidTag):
        dna.decrypt_mapping(a.nonce, tampered, dna.associated_data(paper.code, code_a, centre_a))


def test_finalised_paper_is_locked(client, exam):
    eid = exam["id"]
    assert client.post(f"{BASE}/{eid}/paper/generate").status_code == 409
    assert client.post(f"{BASE}/{eid}/paper/items/1/replace", json={}).status_code == 409
    assert client.patch(f"{BASE}/{eid}", json={"name": "Renamed exam"}).status_code == 409
    assert client.delete(f"{BASE}/{eid}").status_code == 409
    assert client.post(f"{BASE}/{eid}/paper/finalise").status_code == 409


def test_centre_pdf_and_answer_key_follow_the_variant(client, exam):
    paper = paper_of(client, exam)
    items = {it["position"]: it for it in paper["items"]}
    v, m = _mappings(exam["id"])[0]
    r = client.get(f"{BASE}/{exam['id']}/paper/variants/{v.code}/pdf")
    assert r.status_code == 200
    text = pdf_text(r.content)
    assert v.code in text and m["centre"] in text
    assert "MASTER" not in text and "ANSWER KEY" not in text and "DRAFT" not in text
    first_pos, first_perm = m["order"][0]
    master = items[first_pos]
    flat = " ".join(text.split())
    assert f"1. {' '.join(master['text'].split())[:40]}" in flat
    assert f"(A) {' '.join(master['options'][first_perm[0]].split())}" in flat

    r = client.get(f"{BASE}/{exam['id']}/paper/variants/{v.code}/answer-key.pdf")
    assert r.status_code == 200
    lines = [ln.strip() for ln in pdf_text(r.content).splitlines()]
    assert "RESTRICTED" in " ".join(lines)
    for n, (pos, perm) in enumerate(m["order"][:15], start=1):
        letter = "ABCD"[dna.variant_correct_index(items[pos]["correct_index"], perm)]
        ref = f"Master Q{pos} · {items[pos]['code']}"
        i = lines.index(ref)
        assert lines[i - 2].split()[0] == letter and lines[i - 3] == str(n), (n, lines[i - 5:i])


def test_unknown_variant_is_404(client, exam):
    assert client.get(f"{BASE}/{exam['id']}/paper/variants/KVP-0000-000-V001/pdf").status_code == 404


def test_reopen_discards_variants(client, exam):
    with SessionLocal() as db:
        paper_id = db.scalar(select(Paper.id).where(Paper.exam_id == exam["id"]))
    r = client.post(f"{BASE}/{exam['id']}/paper/reopen")
    assert r.status_code == 200 and r.json()["status"] == "draft" and r.json()["sha256"] is None
    with SessionLocal() as db:
        assert db.scalar(select(PaperVariant).where(PaperVariant.paper_id == paper_id)) is None
        assert not db.scalars(select(PaperDNA)).all() or all(
            d.variant is not None for d in db.scalars(select(PaperDNA)))
    assert client.post(f"{BASE}/{exam['id']}/paper/finalise").status_code == 200  # can finalise again


def test_finalise_is_all_or_nothing(client, setup_data, monkeypatch):
    e = make_exam(client, setup_data, name="Rollback exam", centres=5)
    try:
        assert client.post(f"{BASE}/{e['id']}/paper/generate").status_code == 200
        real = dna.encrypt_mapping
        calls = {"n": 0}

        def flaky(mapping, aad):
            calls["n"] += 1
            if calls["n"] == 3:
                raise RuntimeError("disk full")
            return real(mapping, aad)

        monkeypatch.setattr(dna, "encrypt_mapping", flaky)
        r = client.post(f"{BASE}/{e['id']}/paper/finalise")
        assert r.status_code == 500 and "Nothing was saved" in r.json()["detail"]
        monkeypatch.setattr(dna, "encrypt_mapping", real)
        paper = paper_of(client, e)
        assert paper["status"] == "draft" and paper["sha256"] is None and paper["variants"] == 0
        with SessionLocal() as db:
            assert db.scalar(select(PaperVariant).where(PaperVariant.paper_id == paper["id"])) is None
    finally:
        cleanup(client, e["id"])


# ---------- access control ----------

@pytest.mark.parametrize("username", ["admin", "setter01", "trustee1", "centre.online", "auditor"])
def test_only_the_exam_controller_can_use_the_generator(client, auth, exam, username):
    h = auth(username)
    eid = exam["id"]
    for path in [BASE, f"{BASE}/setup", f"{BASE}/{eid}", f"{BASE}/{eid}/paper", f"{BASE}/{eid}/paper/variants",
                 f"{BASE}/{eid}/paper/pdf", f"{BASE}/{eid}/paper/answer-key.pdf"]:
        assert client.get(path, headers=h).status_code == 403, (username, path)
    assert client.post(f"{BASE}/{eid}/paper/generate", headers=h).status_code == 403


def test_centre_operator_cannot_reach_its_own_variant(client, auth, exam):
    variants = client.get(f"{BASE}/{exam['id']}/paper/variants").json()
    h = auth("centre.online")
    for v in variants:
        assert client.get(f"{BASE}/{exam['id']}/paper/variants/{v['code']}/pdf", headers=h).status_code == 403
        assert client.get(f"{BASE}/{exam['id']}/paper/variants/{v['code']}/answer-key.pdf",
                          headers=h).status_code == 403


def test_signed_out_is_401(anon, exam):
    assert anon.get(BASE).status_code == 401
    assert anon.get(f"{BASE}/{exam['id']}/paper/answer-key.pdf").status_code == 401


def test_paper_actions_are_audited(client, exam):
    with SessionLocal() as db:
        rows = list(db.scalars(select(AuditLog).where(AuditLog.category == "paper")))
    actions = {r.action for r in rows}
    assert {"Exam created", "Paper generated", "Question replaced", "Paper finalised", "Paper reopened",
            "Question paper exported", "Answer key exported"} <= actions
    assert all(r.actor == "controller (Exam Controller)" for r in rows)


def test_exam_list_and_setters_untouched(client, exam):
    listed = client.get(BASE).json()
    assert any(e["id"] == exam["id"] and e["paper"]["questions"] == 90 for e in listed)
    with SessionLocal() as db:
        assert db.scalar(select(Exam).where(Exam.id == exam["id"])) is not None
        assert len(db.scalars(select(Setter)).all()) == 40
