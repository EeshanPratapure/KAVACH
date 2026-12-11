"""Paper DNA registry and forensic matching of suspected leaked copies (Phase 9).

Registry
    Every finalised paper version and every centre variant is recorded in an append-only registry
    (models/forensics.py). The variant's question/option order is the Paper DNA created in Phase 5; the
    registry keeps an encrypted copy (same key and AES-GCM binding), so reopening or regenerating a paper
    never erases what was once printed. Question content is stored encrypted too, without answers.

Matching (investigative leads, not proof)
    1. Normalise the evidence text (OCR or PDF text) and locate each master question in it by fuzzy
       alignment of its text, confirmed by its four options (templated questions differ only in numbers,
       so options matter). Ambiguous or weak matches are dropped rather than guessed.
    2. Two independent signals per located question:
       - sequence: the printed question number (or, when unreadable, the relative order of two questions
         of the same section) against each candidate's position for that question;
       - option order: the order in which the question's options appear against each candidate's
         option permutation.
    3. Each observation adds log2 likelihood-ratio "bits" for a candidate (variant or the master copy)
       against a randomly shuffled variant, allowing a 5% error rate for OCR mistakes. Candidates are
       ranked by total bits; a lead is reported only when the top candidate is clearly separated.
    Printed codes (variant / centre IDs in a header) are reported but never scored: they are trivial to
    crop, alter or forge.
"""

import json
import math
import os
import re
import unicodedata
import uuid
from datetime import datetime, timezone
from itertools import permutations
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException
from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from config import settings
from models import DnaPaperRecord, DnaRegistryEntry, EvidenceFile, Exam, Paper, PaperVariant
from services import paper_dna as dna
from services import paper_generator as gen
from utils.hashing import canonical_json, sha256_hex

ENGINE = "KAVACH Paper DNA matcher v1"
DISCLAIMER = ("Investigative lead only. A match shows which registered paper variant the evidence most "
              "resembles; it is not proof that a leak happened at that centre or that any person is "
              "responsible. Confirm through independent investigation.")
LETTERS = "ABCD"

ERROR_RATE = 0.05          # chance that one observation is wrong (OCR misread, damaged copy)
MIN_QUESTIONS = 3          # fewer located questions -> insufficient evidence, no candidates
MIN_SIGNALS = 3            # fewer usable observations -> insufficient evidence
STRONG = (20.0, 10.0)      # (minimum bits, minimum margin over the runner-up)
MODERATE = (12.0, 6.0)
Q_MIN_SCORE = 80           # question-text similarity needed to locate a question
COMBINED_MIN = 75          # question + option similarity
AMBIGUITY_MARGIN = 3       # a rival within this many points on the same text -> drop as ambiguous
SHORT_OPTION = 6           # options this short (normalised) must match exactly


def now() -> datetime:
    return datetime.now(timezone.utc)


# =====================================================================================
# Registry
# =====================================================================================

def content_aad(paper_code: str, paper_sha256: str) -> bytes:
    return f"KAVACH-DNA-CONTENT|{paper_code}|{paper_sha256}".encode()


def _paper_content(paper: Paper) -> list[dict]:
    """Question content in master order — what a candidate could see. No answers, no explanations."""
    return [{"position": it.position, "code": it.snapshot["code"], "text": it.snapshot["text"],
             "options": list(it.snapshot["options"]), "topic": it.snapshot["topic"]["code"],
             "difficulty": it.difficulty}
            for it in sorted(paper.items, key=lambda it: it.position)]


def register_paper(db: Session, paper: Paper, exam: Exam) -> DnaPaperRecord:
    """Record a finalised paper and its variants (idempotent). Called when a paper is finalised and
    by sync() for papers finalised before the registry existed."""
    record = db.scalar(select(DnaPaperRecord).where(DnaPaperRecord.paper_code == paper.code,
                                                    DnaPaperRecord.paper_sha256 == paper.sha256))
    if record is None:
        content = _paper_content(paper)
        text = canonical_json(content)
        key = dna.load_key()
        nonce = os.urandom(12)
        record = DnaPaperRecord(
            paper_id=paper.id, paper_code=paper.code, paper_version=paper.version, paper_sha256=paper.sha256,
            exam_id=exam.id, exam_code=exam.code, exam_name=exam.name, exam_date=exam.exam_date,
            questions=len(content), sections=gen.sections(paper, exam), content_sha256=sha256_hex(text),
            key_id=dna.key_id(key), nonce=nonce,
            ciphertext=AESGCM(key).encrypt(nonce, text.encode("utf-8"), content_aad(paper.code, paper.sha256)),
            registered_at=now())
        db.add(record)
        db.flush()
    elif record.status != "active":
        record.status, record.discarded_at, record.paper_id = "active", None, paper.id
    known = {e.fingerprint: e for e in record.entries}
    for v in paper.variants:
        entry = known.get(v.fingerprint)
        if entry is None:
            row = v.dna
            db.add(DnaRegistryEntry(
                record_id=record.id, variant_code=v.code, centre_id=v.centre_id, centre_code=v.centre.code,
                centre_name=v.centre.name, centre_city=v.centre.city or "", centre_mode=v.centre.mode,
                fingerprint=v.fingerprint, key_id=row.key_id, nonce=row.nonce, ciphertext=row.ciphertext,
                registered_at=v.created_at or now()))
        elif entry.status != "active":
            entry.status, entry.discarded_at = "active", None
    db.flush()
    return record


def sync(db: Session) -> None:
    """Bring the registry up to date: add papers/variants it hasn't seen and mark entries whose live
    variant was discarded (paper reopened). Nothing is ever deleted."""
    papers = db.scalars(select(Paper).where(Paper.sha256.is_not(None))
                        .options(selectinload(Paper.variants).selectinload(PaperVariant.centre),
                                 selectinload(Paper.variants).selectinload(PaperVariant.dna),
                                 selectinload(Paper.items), selectinload(Paper.exam))).all()
    live: set[str] = set()
    registered = set(db.scalars(select(DnaRegistryEntry.fingerprint)))
    for p in papers:
        fps = {v.fingerprint for v in p.variants}
        live |= fps
        if p.variants and p.exam is not None and not fps <= registered:
            register_paper(db, p, p.exam)
    stamp = now()
    for e in db.scalars(select(DnaRegistryEntry).where(DnaRegistryEntry.status == "active")):
        if e.fingerprint not in live:
            e.status, e.discarded_at = "discarded", stamp
    for r in db.scalars(select(DnaPaperRecord).where(DnaPaperRecord.status == "active")
                        .options(selectinload(DnaPaperRecord.entries))):
        if not any(e.status == "active" for e in r.entries):
            r.status, r.discarded_at = "discarded", stamp
    db.flush()


def record_content(record: DnaPaperRecord) -> list[dict]:
    try:
        text = AESGCM(dna.load_key()).decrypt(record.nonce, record.ciphertext,
                                              content_aad(record.paper_code, record.paper_sha256))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Registry content for {record.paper_code} could not be decrypted — the "
                                 "Paper DNA key is missing or the record was altered.") from exc
    return json.loads(text.decode("utf-8"))


def entry_mapping(record: DnaPaperRecord, entry: DnaRegistryEntry) -> dict:
    """The decrypted Paper DNA of one variant. Server-side only — never returned by an API."""
    return dna.decrypt_mapping(entry.nonce, entry.ciphertext,
                               dna.associated_data(record.paper_code, entry.variant_code, entry.centre_code))


def verify_record(record: DnaPaperRecord) -> dict:
    """Check that the registry is intact and that every variant keeps identical content: the same 90
    questions (so the same marks), each topic section in place with the same difficulty mix, valid option
    shuffles, and fingerprints that still match their mappings."""
    checks: list[dict] = []
    failures: list[dict] = []

    def check(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    try:
        content = record_content(record)
    except HTTPException as exc:
        check("Content decrypts", False, str(exc.detail))
        return {"ok": False, "checks": checks, "variants_checked": 0, "failures": failures}
    check("Content decrypts", True, "AES-256-GCM authentication passed")
    check("Content hash", sha256_hex(canonical_json(content)) == record.content_sha256,
          f"SHA-256 {record.content_sha256[:16]}…")
    positions = [c["position"] for c in content]
    by_pos = {c["position"]: c for c in content}
    check("90 questions", sorted(positions) == list(range(1, 91)) and len(content) == 90,
          f"{len(content)} questions in master order")
    flat = [p for sec in record.sections for p in sec]
    sec_ok = sorted(flat) == sorted(positions) and all(
        len({by_pos[p]["topic"] for p in sec}) == 1 and len(sec) == 9 for sec in record.sections)
    check("Sections", sec_ok, f"{len(record.sections)} topic sections of 9 questions")
    master_diff = [sorted(by_pos[p]["difficulty"] for p in sec) for sec in record.sections]

    checked = 0
    for e in record.entries:
        problems: list[str] = []
        try:
            m = entry_mapping(record, e)
        except Exception:  # noqa: BLE001
            failures.append({"variant": e.variant_code, "centre": e.centre_code,
                             "problems": ["Paper DNA does not decrypt (altered record or wrong key)"]})
            continue
        checked += 1
        if (m.get("paper"), m.get("variant"), m.get("centre"), m.get("paper_sha256")) != \
                (record.paper_code, e.variant_code, e.centre_code, record.paper_sha256):
            problems.append("mapping is bound to a different paper, variant or centre")
        order = m.get("order") or []
        if sorted(p for p, _ in order) != sorted(positions):
            problems.append("does not contain exactly the 90 master questions")
        start = 0
        for i, sec in enumerate(record.sections):
            block = [p for p, _ in order[start:start + len(sec)]]
            if sorted(block) != sorted(sec):
                problems.append(f"section {i + 1} questions moved out of their section")
            elif sorted(by_pos[p]["difficulty"] for p in block) != master_diff[i]:
                problems.append(f"section {i + 1} difficulty mix differs")
            start += len(sec)
        if any(sorted(perm) != [0, 1, 2, 3] for _, perm in order):
            problems.append("an option shuffle is not a permutation of the four options")
        if dna.fingerprint(record.paper_sha256, order) != e.fingerprint:
            problems.append("fingerprint does not match the mapping")
        if problems:
            failures.append({"variant": e.variant_code, "centre": e.centre_code, "problems": problems})
    check("Variants", not failures and checked == len(record.entries),
          f"{checked} of {len(record.entries)} variants decrypted; {len(failures)} with problems")
    check("Marks and difficulty", not failures,
          "Every variant has the same 90 questions (identical marks) and the same difficulty mix per section"
          if not failures else "See the variant problems below")
    return {"ok": all(c["ok"] for c in checks), "checks": checks, "variants_checked": checked,
            "failures": failures}


# =====================================================================================
# Evidence storage (originals kept encrypted, verified on every read)
# =====================================================================================

def _evidence_key() -> bytes:
    path = Path(settings.evidence_key_file)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(path, "xb") as f:
                f.write(AESGCM.generate_key(bit_length=256))
        except FileExistsError:
            pass
    key = path.read_bytes()
    if len(key) != 32:
        raise RuntimeError(f"Evidence key at {path} is not 32 bytes.")
    return key


def evidence_aad(inv_code: str, sha256: str) -> bytes:
    return f"KAVACH-EVIDENCE|{inv_code}|{sha256}".encode()


def store_evidence(inv_code: str, data: bytes, sha256: str) -> tuple[str, bytes, str]:
    key = _evidence_key()
    nonce = os.urandom(12)
    folder = Path(settings.evidence_dir) / inv_code
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{inv_code}/{uuid.uuid4().hex}.kvev"
    (Path(settings.evidence_dir) / name).write_bytes(AESGCM(key).encrypt(nonce, data, evidence_aad(inv_code, sha256)))
    return name, nonce, dna.key_id(key)


def read_evidence(inv_code: str, ev: EvidenceFile) -> bytes:
    path = Path(settings.evidence_dir) / ev.stored_name
    if not path.is_file():
        raise HTTPException(410, "The stored evidence file is missing.")
    try:
        data = AESGCM(_evidence_key()).decrypt(ev.nonce, path.read_bytes(), evidence_aad(inv_code, ev.sha256))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, "The stored evidence failed its integrity check (altered file or wrong key).") from exc
    if sha256_hex(data) != ev.sha256:
        raise HTTPException(500, "The stored evidence does not match its recorded SHA-256.")
    return data


# =====================================================================================
# Text normalisation and question location
# =====================================================================================

def normalise(raw: str) -> tuple[str, list[int]]:
    """Lower-case alphanumerics separated by single spaces, with a map back to raw offsets.
    Thousands separators inside numbers are dropped ("4,690" -> "4690")."""
    out: list[str] = []
    idx: list[int] = []
    space = True
    n = len(raw)
    for i, ch in enumerate(raw):
        if ch == "," and 0 < i < n - 1 and raw[i - 1].isdigit() and raw[i + 1].isdigit():
            continue
        for c in unicodedata.normalize("NFKC", ch).lower():
            if c.isalnum():
                out.append(c)
                idx.append(i)
                space = False
            elif not space:
                out.append(" ")
                idx.append(i)
                space = True
    return "".join(out), idx


def norm(text: str) -> str:
    return normalise(text)[0].strip()


_NUMBER_BEFORE = re.compile(r"(?:^|\n|\s{2,}|\|)\s*(?:q(?:uestion)?\s*\.?\s*)?(\d{1,3})\s*[.):]\s*$", re.IGNORECASE)


def _find_option(opt: str, region: str) -> tuple[float, int | None]:
    if not opt or not region:
        return 0.0, None
    if len(opt) <= SHORT_OPTION:
        m = re.search(rf"(?<![a-z0-9]){re.escape(opt)}(?![a-z0-9])", region)
        return (100.0, m.start()) if m else (0.0, None)
    al = fuzz.partial_ratio_alignment(opt, region, score_cutoff=75)
    return (al.score, al.dest_start) if al else (0.0, None)


def locate(content: list[dict], raw: str) -> dict:
    """Find master questions in the evidence. Returns located questions in evidence order plus counts
    of what was dropped. Weak or ambiguous matches are dropped, never guessed."""
    ev, idx = normalise(raw)
    if not ev.strip():
        return {"found": [], "ambiguous": 0}
    cands = []
    for q in content:
        qn = norm(q["text"])
        if len(qn) < 12:
            continue
        al = fuzz.partial_ratio_alignment(qn, ev, score_cutoff=Q_MIN_SCORE - 10)
        if not al:
            continue
        opts = [norm(o) for o in q["options"]]
        span = sum(len(o) for o in opts) * 2 + 80
        region = ev[al.dest_end: al.dest_end + min(span, 700)]
        oscore = sum(_find_option(o, region)[0] for o in opts) / 4
        # Options confirm a question but never count against it (they may be cropped off): a stem alone
        # needs about 94% similarity, which still separates templated questions that differ in a number.
        combined = max(0.6 * al.score + 0.4 * oscore, 0.8 * al.score)
        cands.append({"q": q, "qscore": al.score, "oscore": oscore, "score": combined,
                      "start": al.dest_start, "end": al.dest_end})

    def overlap(a, b) -> bool:
        inter = min(a["end"], b["end"]) - max(a["start"], b["start"])
        return inter > 0.3 * min(a["end"] - a["start"], b["end"] - b["start"])

    cands.sort(key=lambda c: -c["score"])
    accepted, ambiguous = [], 0
    for c in cands:
        if c["qscore"] < Q_MIN_SCORE or c["score"] < COMBINED_MIN:
            continue
        if any(overlap(c, a) for a in accepted):
            continue
        rivals = [o for o in cands if o is not c and overlap(c, o)]
        if any(o["score"] >= c["score"] - AMBIGUITY_MARGIN for o in rivals):
            ambiguous += 1
            # Block the region so a weaker rival can't claim it either.
            accepted.append({**c, "drop": True})
            continue
        accepted.append(c)
    found = sorted((c for c in accepted if not c.get("drop")), key=lambda c: c["start"])

    for i, c in enumerate(found):
        q = c["q"]
        nxt = found[i + 1]["start"] if i + 1 < len(found) else len(ev)
        region = ev[c["end"]: min(nxt, c["end"] + 700)]
        hits = []
        for k, o in enumerate(q["options"]):
            score, pos = _find_option(norm(o), region)
            if pos is not None and score >= 80:
                hits.append((pos, k))
        hits.sort()
        order, seen_pos = [], set()
        for pos, k in hits:
            if pos in seen_pos:
                continue
            seen_pos.add(pos)
            order.append(k)
        c["options_seen"] = order  # master option indices in the order they appear
        raw_start = idx[c["start"]] if c["start"] < len(idx) else 0
        m = _NUMBER_BEFORE.search(raw[max(0, raw_start - 16): raw_start])
        c["number"] = int(m.group(1)) if m else None
    return {"found": found, "ambiguous": ambiguous}


# =====================================================================================
# Scoring
# =====================================================================================

def _llr(match: bool, k: int) -> float:
    """log2 likelihood ratio for one observation with k equally likely outcomes under a random variant."""
    if match:
        return math.log2((1 - ERROR_RATE) * k)
    return math.log2(ERROR_RATE * k / (k - 1))


_PERMS = [list(p) for p in permutations(range(4))]


def _options_consistent(perm: list[int], seen: list[int]) -> bool:
    s = set(seen)
    return [k for k in perm if k in s] == seen


def _candidate_rows(record: DnaPaperRecord, content: list[dict]) -> list[dict]:
    # The master copy prints questions in master position order with options unshuffled.
    master_order = [[c["position"], [0, 1, 2, 3]] for c in sorted(content, key=lambda c: c["position"])]
    rows = [{"kind": "master", "entry": None, "order": master_order}]
    for e in record.entries:
        try:
            rows.append({"kind": "variant", "entry": e, "order": entry_mapping(record, e)["order"]})
        except Exception:  # noqa: BLE001  (unreadable entry: reported by verify, skipped here)
            continue
    return rows


def analyse(db: Session, raw_text: str, exam_id: int | None = None) -> dict:
    """Match evidence text against the registry. Returns a JSON-safe result."""
    sync(db)
    q = select(DnaPaperRecord).options(selectinload(DnaPaperRecord.entries)).order_by(DnaPaperRecord.id)
    if exam_id:
        q = q.where(DnaPaperRecord.exam_id == exam_id)
    records = db.scalars(q).all()
    text_sha = sha256_hex(raw_text.encode("utf-8"))
    ev_chars = len(norm(raw_text))
    base = {"engine": ENGINE, "text_sha256": text_sha, "disclaimer": DISCLAIMER,
            "generated_at": now().isoformat(), "error_rate": ERROR_RATE,
            "thresholds": {"min_questions": MIN_QUESTIONS, "strong": list(STRONG), "moderate": list(MODERATE)}}

    infos = []
    for r in records:
        content = record_content(r)
        loc = locate(content, raw_text)
        infos.append({"record": r, "content": content, "loc": loc, "n": len(loc["found"])})
    best = max(infos, key=lambda i: (i["n"], i["record"].status == "active", i["record"].id), default=None)
    others = [i for i in infos if i is not best and i["n"] >= MIN_QUESTIONS]

    quality = {"characters": ev_chars, "registry_papers": len(records), "questions_identified": 0,
               "numbers_read": 0, "options_full": 0, "options_partial": 0, "ambiguous_dropped": 0,
               "implausible_numbers": 0}
    notes: list[str] = []
    printed = printed_identifiers(raw_text)
    result = {**base, "quality": quality, "paper": None, "other_papers": [], "outcome": "insufficient",
              "candidates": [], "questions": [], "margin_bits": 0.0, "candidates_considered": 0,
              "printed_identifiers": printed, "notes": notes}

    if not records:
        notes.append("The Paper DNA registry has no finalised papers" + (" for this exam." if exam_id else "."))
        result["outcome_text"] = "No registered papers to compare against."
        return result
    if ev_chars < 40:
        notes.append("Almost no readable text was extracted. Try a clearer scan or correct the text by hand.")

    rec, content, loc = best["record"], best["content"], best["loc"]
    found = loc["found"]
    quality["ambiguous_dropped"] = loc["ambiguous"]
    result["other_papers"] = [{"paper_code": o["record"].paper_code, "version": o["record"].paper_version,
                               "exam_code": o["record"].exam_code, "questions_identified": o["n"]} for o in others]
    result["paper"] = {"record_id": rec.id, "paper_code": rec.paper_code, "version": rec.paper_version,
                       "exam_id": rec.exam_id, "exam_code": rec.exam_code, "exam_name": rec.exam_name,
                       "status": rec.status, "variants": len(rec.entries)}

    # Section ranges: positions a question of section s can take in ANY variant.
    sec_of: dict[int, int] = {}
    sec_range: list[tuple[int, int]] = []
    start = 1
    for s, sec in enumerate(rec.sections):
        for p in sec:
            sec_of[p] = s
        sec_range.append((start, start + len(sec) - 1))
        start += len(sec)

    for c in found:
        n = c["number"]
        if n is not None:
            lo, hi = sec_range[sec_of[c["q"]["position"]]]
            if not lo <= n <= hi:
                c["number"] = None
                quality["implausible_numbers"] += 1
    quality["questions_identified"] = len(found)
    quality["numbers_read"] = sum(1 for c in found if c["number"] is not None)
    quality["options_full"] = sum(1 for c in found if len(c["options_seen"]) == 4)
    quality["options_partial"] = sum(1 for c in found if 2 <= len(c["options_seen"]) < 4)

    # Observations (independent of candidates).
    obs = []
    last_in_section: dict[int, dict] = {}
    for i, c in enumerate(found):
        mp = c["q"]["position"]
        s = sec_of[mp]
        k = len(rec.sections[s])
        seq = None
        if c["number"] is not None:
            seq = ("number", c["number"], k)
        elif s in last_in_section:
            seq = ("after", last_in_section[s]["q"]["position"], 2)
        last_in_section[s] = c
        seen = c["options_seen"] if len(c["options_seen"]) >= 2 else None
        obs.append({"i": i, "mp": mp, "seq": seq, "seen": seen})
    signals = sum((o["seq"] is not None) + (o["seen"] is not None) for o in obs)

    if len(found) < MIN_QUESTIONS or signals < MIN_SIGNALS:
        notes.append(f"Only {len(found)} question(s) of {rec.paper_code} could be identified with "
                     f"{signals} usable signal(s); at least {MIN_QUESTIONS} questions and {MIN_SIGNALS} "
                     "signals are needed. No candidate is reported.")
        if loc["ambiguous"]:
            notes.append(f"{loc['ambiguous']} passage(s) matched more than one question equally well and were ignored.")
        result["outcome_text"] = "Insufficient evidence — no candidate is reported."
        result["questions"] = _question_rows(found, content, [])
        return result

    # Score every candidate.
    scored = []
    for row in _candidate_rows(rec, content):
        pos_of, perm_of = {}, {}
        for n_pos, (mp, perm) in enumerate(row["order"], start=1):
            pos_of[mp], perm_of[mp] = n_pos, perm
        sb = ob = 0.0
        sm = sx = om = ox = 0
        per_q = []
        for o in obs:
            seq_ok = opt_ok = None
            if o["seq"] is not None:
                kind, val, k = o["seq"]
                seq_ok = pos_of[o["mp"]] == val if kind == "number" else pos_of[val] < pos_of[o["mp"]]
                sb += _llr(seq_ok, k)
                sm, sx = sm + seq_ok, sx + (not seq_ok)
            if o["seen"] is not None:
                m = len(o["seen"])
                opt_ok = _options_consistent(perm_of[o["mp"]], o["seen"])
                ob += _llr(opt_ok, math.factorial(m))
                om, ox = om + opt_ok, ox + (not opt_ok)
            per_q.append({"position": pos_of[o["mp"]], "sequence_match": seq_ok, "options_match": opt_ok,
                          "option_order": "".join(LETTERS[k] for k in perm_of[o["mp"]])})
        scored.append({"row": row, "bits": sb + ob, "seq": (sm, sx, sb), "opt": (om, ox, ob), "per_q": per_q})
    scored.sort(key=lambda s: (-s["bits"], s["row"]["entry"].variant_code if s["row"]["entry"] else ""))
    top = scored[0]
    second = scored[1] if len(scored) > 1 else None
    margin = top["bits"] - (second["bits"] if second else 0.0)
    if top["bits"] >= STRONG[0] and margin >= STRONG[1]:
        outcome = "strong"
    elif top["bits"] >= MODERATE[0] and margin >= MODERATE[1]:
        outcome = "moderate"
    else:
        outcome = "inconclusive"

    def cand(rank: int, s: dict) -> dict:
        e = s["row"]["entry"]
        out = {"rank": rank, "kind": s["row"]["kind"], "score_bits": round(s["bits"], 2),
               "behind_top_bits": round(top["bits"] - s["bits"], 2),
               "sequence": {"matches": s["seq"][0], "mismatches": s["seq"][1], "bits": round(s["seq"][2], 2)},
               "options": {"matches": s["opt"][0], "mismatches": s["opt"][1], "bits": round(s["opt"][2], 2)}}
        if e is None:
            out.update({"entry_id": None, "variant_code": f"{rec.paper_code} (master)", "fingerprint": "",
                        "status": rec.status,
                        "centre": {"code": "—", "name": "Master copy — not a centre variant", "city": "", "mode": ""}})
        else:
            out.update({"entry_id": e.id, "variant_code": e.variant_code, "fingerprint": e.fingerprint[:16],
                        "status": e.status,
                        "centre": {"code": e.centre_code, "name": e.centre_name, "city": e.centre_city,
                                   "mode": e.centre_mode}})
        return out

    result["candidates"] = [cand(i + 1, s) for i, s in enumerate(scored[:10])]
    result["candidates_considered"] = len(scored)
    result["margin_bits"] = round(margin, 2)
    result["outcome"] = outcome
    tied = sum(1 for s in scored if top["bits"] - s["bits"] < MODERATE[1])
    result["tied_candidates"] = tied
    label = result["candidates"][0]["variant_code"]
    where = result["candidates"][0]["centre"]["code"]
    result["outcome_text"] = {
        "strong": f"Strong lead: the evidence matches {label} ({where}) far better than any other registered copy.",
        "moderate": f"Moderate lead: the evidence matches {label} ({where}) better than other copies, "
                    "but more evidence would strengthen it.",
        "inconclusive": (f"Inconclusive: {tied} registered copies fit the evidence about equally well, so no "
                         "single candidate is reported as a lead." if tied > 1 else
                         f"Inconclusive: the evidence is too weak ({top['bits']:.1f} bits; a lead needs at least "
                         f"{MODERATE[0]:.0f} bits and a {MODERATE[1]:.0f}-bit margin), so no candidate is reported "
                         "as a lead."),
    }[outcome]
    result["questions"] = _question_rows(found, content, scored[:3] if outcome != "inconclusive" else [])
    if quality["numbers_read"] == 0:
        notes.append("No question numbers were readable, so the sequence signal uses relative order only (weaker).")
    if quality["options_full"] + quality["options_partial"] == 0:
        notes.append("No option order could be read, so only the sequence signal was used.")
    if loc["ambiguous"]:
        notes.append(f"{loc['ambiguous']} passage(s) matched more than one question equally well and were ignored.")
    if quality["implausible_numbers"]:
        notes.append(f"{quality['implausible_numbers']} question number(s) were outside their section and were "
                     "treated as unreadable (likely OCR errors).")
    if top["row"]["kind"] == "master":
        notes.append("The best match is the MASTER copy, not a centre variant: look at who could access the master "
                     "paper (Exam Controller exports), not at a centre.")
    if printed["variant_codes"] or printed["centre_codes"]:
        top_code = result["candidates"][0]["variant_code"]
        agrees = top_code in printed["variant_codes"] or (
            top["row"]["kind"] == "master" and rec.paper_code in printed["paper_codes"])
        printed["agrees_with_top"] = agrees if outcome != "inconclusive" else None
        if outcome != "inconclusive" and not agrees and printed["variant_codes"]:
            notes.append("A printed variant code disagrees with the Paper DNA match. Printed codes are easy to "
                         "alter; the header may have been changed. Treat this as a point to investigate.")
    return result


def _question_rows(found: list[dict], content: list[dict], top: list[dict]) -> list[dict]:
    rows = []
    for i, c in enumerate(found):
        q = c["q"]
        rows.append({
            "evidence_index": i + 1, "evidence_number": c.get("number"), "master_position": q["position"],
            "master_code": q["code"], "topic": q["topic"], "excerpt": q["text"][:90],
            "text_similarity": round(c["qscore"], 1), "option_similarity": round(c["oscore"], 1),
            "options_seen": "".join(LETTERS[k] for k in c.get("options_seen", [])),
            "candidates": [{**s["per_q"][i], "rank": r + 1} for r, s in enumerate(top)],
        })
    return rows


_VARIANT_CODE = re.compile(r"\bKVP-\d{4}-\d{3}-V\d{3}\b")
_PAPER_CODE = re.compile(r"\bKVP-\d{4}-\d{3}\b(?!-V)")
_CENTRE_CODE = re.compile(r"\bKV-[A-Z]{3}-\d{3}\b")
_EXAM_CODE = re.compile(r"\bEX-\d{4}-\d{3}\b")


def printed_identifiers(raw: str) -> dict:
    up = raw.upper()
    uniq = lambda xs: sorted(set(xs))  # noqa: E731
    return {"variant_codes": uniq(_VARIANT_CODE.findall(up)), "paper_codes": uniq(_PAPER_CODE.findall(up)),
            "centre_codes": uniq(_CENTRE_CODE.findall(up)), "exam_codes": uniq(_EXAM_CODE.findall(up)),
            "agrees_with_top": None,
            "note": "Printed codes are reported for context only and never scored: they are easy to crop, "
                    "alter or forge."}
