"""Phase 9: Paper DNA registry and forensic leak investigation.

Evidence is built the way a leak would look: the real variant / master PDFs exported by the Exam
Controller, cropped text-only pages, OCR-damaged text and blurred images. PaddleOCR itself is not run in
tests (slow, model download); for image uploads the OCR engine is replaced by a stub that returns the
damaged text a blurred photo would produce, and that is what the matcher sees.
"""

import io
import random

import pymupdf
import pytest
from PIL import Image, ImageDraw, ImageFilter
from sqlalchemy import select

from config import settings
from database import SessionLocal
from models import AuditLog, DnaPaperRecord, DnaRegistryEntry
from services import forensics as fx
from services import ocr
from tests.test_trustee_approval import new_exam

FX = "/api/forensics"
EXAMS = "/api/exams"


@pytest.fixture(scope="module")
def case(client, auth):
    exam = new_exam(client, "Forensics Exam", centres=6)
    variants = client.get(f"{EXAMS}/{exam['id']}/paper/variants").json()
    h = auth("auditor")
    r = client.post(f"{FX}/investigations", headers=h,
                    json={"title": "Suspected leak on social media", "exam_id": exam["id"],
                          "description": "Photo of a paper page shared before the exam."})
    assert r.status_code == 201, r.text
    return {"exam": exam, "variants": variants, "h": h, "inv": r.json()}


def _record(exam_id: int) -> tuple[DnaPaperRecord, dict, dict]:
    """Server-side view of the registry (tests only): record, content by position, mappings by variant."""
    with SessionLocal() as db:
        rec = db.scalar(select(DnaPaperRecord).where(DnaPaperRecord.exam_id == exam_id,
                                                     DnaPaperRecord.status == "active"))
        content = {c["position"]: c for c in fx.record_content(rec)}
        maps = {e.variant_code: fx.entry_mapping(rec, e)["order"] for e in rec.entries if e.status == "active"}
        return rec, content, maps


def render(content: dict, order: list, numbers: bool = True, only: set[int] | None = None) -> str:
    lines = []
    for n, (pos, perm) in enumerate(order, start=1):
        if only and n not in only:
            continue
        q = content[pos]
        lines.append((f"{n}. " if numbers else "") + q["text"])
        lines += [f"({'ABCD'[j]}) {q['options'][k]}" for j, k in enumerate(perm)]
    return "\n".join(lines)


def text_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    lines = text.splitlines()
    for i in range(0, len(lines), 45):
        page = doc.new_page()
        page.insert_textbox(page.rect + (40, 40, -40, -40), "\n".join(lines[i:i + 45]), fontsize=9, fontname="helv")
    out = doc.tobytes()
    doc.close()
    return out


def png(text: str, blur: float = 0) -> bytes:
    img = Image.new("RGB", (900, 1200), "white")
    ImageDraw.Draw(img).multiline_text((20, 20), text[:3000], fill="black")
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def damage(text: str, seed: int = 7) -> str:
    """OCR-style damage: confused characters, dropped characters, some numbering lost."""
    rnd = random.Random(seed)
    swap = {"o": "0", "0": "o", "l": "1", "1": "l", "e": "c", "S": "5", "rn": "m"}
    out = []
    for ch in text:
        r = rnd.random()
        if r < 0.03:
            continue
        out.append(swap.get(ch, ch) if r < 0.10 else ch)
    return "".join(out).replace("7. ", "7 ").replace("3. ", "3, ")


def upload(client, case, name: str, data: bytes):
    return client.post(f"{FX}/investigations/{case['inv']['id']}/evidence", headers=case["h"],
                       files={"file": (name, data)})


def top(ev: dict) -> dict:
    return ev["latest"]["result"]["candidates"][0]


# ---------------------------------------------------------------- access

def test_only_the_audit_officer_can_investigate(client, auth, anon, case):
    inv = case["inv"]["id"]
    for user in ("admin", "controller", "setter01", "trustee1", "centre.offline", "centre.online"):
        h = auth(user)
        assert client.get(f"{FX}/overview", headers=h).status_code == 403, user
        assert client.get(f"{FX}/registry/lookup?q=KVP", headers=h).status_code == 403, user
        assert client.post(f"{FX}/investigations", headers=h, json={"title": "Not allowed here"}).status_code == 403
        assert client.get(f"{FX}/investigations/{inv}", headers=h).status_code == 403, user
        assert client.get(f"{FX}/investigations/{inv}/report.pdf", headers=h).status_code == 403, user
    assert anon.get(f"{FX}/overview").status_code == 401
    assert client.get(f"{FX}/overview", headers=case["h"]).status_code == 200


# ---------------------------------------------------------------- registry

def test_registry_records_every_variant_but_never_returns_mappings(client, case):
    h = case["h"]
    ov = client.get(f"{FX}/overview", headers=h).json()
    rec = next(r for r in ov["registry"] if r["exam_id"] == case["exam"]["id"])
    assert rec["variants"] == rec["active_variants"] == len(case["variants"]) == 6
    page = client.get(f"{FX}/registry/records/{rec['id']}/variants", headers=h).json()
    assert page["total"] == 6
    v = case["variants"][2]
    entry = next(e for e in page["items"] if e["variant_code"] == v["code"])
    assert entry["fingerprint"] == v["fingerprint"] and entry["centre_code"] == v["centre"]["code"]
    found = client.get(f"{FX}/registry/lookup?q={v['fingerprint'][:12]}", headers=h).json()
    assert [e["variant_code"] for e in found] == [v["code"]]
    assert client.get(f"{FX}/registry/lookup?q={v['code']}", headers=h).json()[0]["fingerprint"] == v["fingerprint"]
    for body in (ov, page, found):
        text = str(body).lower()
        assert "'order'" not in text and "correct_index" not in text and "ciphertext" not in text
    report = client.post(f"{FX}/registry/records/{rec['id']}/verify", headers=h).json()
    assert report["ok"] and report["variants_checked"] == 6, report
    assert {c["name"] for c in report["checks"]} >= {"90 questions", "Sections", "Variants", "Marks and difficulty"}


def test_tampered_registry_entry_is_detected(client, case):
    rec, _c, _m = _record(case["exam"]["id"])
    with SessionLocal() as db:
        e = db.scalar(select(DnaRegistryEntry).where(DnaRegistryEntry.record_id == rec.id).limit(1))
        original = e.ciphertext
        e.ciphertext = bytes([original[0] ^ 1]) + original[1:]
        db.commit()
        try:
            report = client.post(f"{FX}/registry/records/{rec.id}/verify", headers=case["h"]).json()
            assert not report["ok"]
            assert report["failures"][0]["variant"] == e.variant_code
        finally:
            e.ciphertext = original
            db.commit()


# ---------------------------------------------------------------- matching

def test_exact_variant_pdf_is_traced_to_its_centre(client, case):
    v = case["variants"][2]
    pdf = client.get(f"{EXAMS}/{case['exam']['id']}/paper/variants/{v['code']}/pdf").content
    r = upload(client, case, "leaked.pdf", pdf)
    assert r.status_code == 201, r.text
    ev = r.json()
    res = ev["latest"]["result"]
    assert res["outcome"] == "strong", res["outcome_text"]
    assert top(ev)["variant_code"] == v["code"] and top(ev)["centre"]["code"] == v["centre"]["code"]
    assert res["quality"]["questions_identified"] == 90
    assert res["printed_identifiers"]["agrees_with_top"] is True
    assert "not proof" in res["disclaimer"]
    # The original is preserved byte for byte, encrypted at rest, and its hash re-checked on download.
    f = client.get(f"{FX}/investigations/{case['inv']['id']}/evidence/{ev['id']}/file", headers=case["h"])
    assert f.status_code == 200 and f.content == pdf and f.headers["x-evidence-sha256"] == ev["sha256"]
    stored = list((__import__("pathlib").Path(settings.evidence_dir)).rglob("*.kvev"))
    assert stored and all(pdf not in p.read_bytes() and b"%PDF" not in p.read_bytes()[:8] for p in stored)


def test_partial_cropped_page_without_header_still_matches(client, case):
    _rec, content, maps = _record(case["exam"]["id"])
    v = case["variants"][4]["code"]
    text = render(content, maps[v], only=set(range(28, 35)))  # one page, no header or codes
    ev = upload(client, case, "page-4-crop.pdf", text_pdf(text)).json()
    res = ev["latest"]["result"]
    assert res["outcome"] in ("strong", "moderate"), res
    assert top(ev)["variant_code"] == v
    assert res["printed_identifiers"]["variant_codes"] == []
    rows = res["questions"]
    assert len(rows) == 7 and all(row["candidates"][0]["sequence_match"] for row in rows)


def test_master_copy_points_to_the_master_not_a_centre(client, case):
    pdf = client.get(f"{EXAMS}/{case['exam']['id']}/paper/pdf").content
    ev = upload(client, case, "master.pdf", pdf).json()
    assert ev["latest"]["outcome"] == "strong"
    assert top(ev)["kind"] == "master" and top(ev)["entry_id"] is None
    assert any("MASTER" in n for n in ev["latest"]["result"]["notes"])


def test_ocr_errors_are_tolerated(client, case):
    _rec, content, maps = _record(case["exam"]["id"])
    v = case["variants"][1]["code"]
    text = damage(render(content, maps[v], only=set(range(10, 28))))
    ev = upload(client, case, "ocr-damaged.pdf", text_pdf(text)).json()
    assert ev["latest"]["outcome"] in ("strong", "moderate")
    assert top(ev)["variant_code"] == v


def test_wrong_variant_is_not_reported_and_forged_header_is_flagged(client, case):
    _rec, content, maps = _record(case["exam"]["id"])
    real, framed = case["variants"][0]["code"], case["variants"][3]["code"]
    text = f"KAVACH | Paper ID {framed}\n" + render(content, maps[real], only=set(range(1, 12)))
    ev = upload(client, case, "framed.pdf", text_pdf(text)).json()
    res = ev["latest"]["result"]
    assert top(ev)["variant_code"] == real and top(ev)["variant_code"] != framed
    framed_row = next((c for c in res["candidates"] if c["variant_code"] == framed), None)
    assert framed_row is None or framed_row["score_bits"] < top(ev)["score_bits"] - 10
    assert res["printed_identifiers"]["agrees_with_top"] is False
    assert any("disagrees" in n for n in res["notes"])


def test_blurred_photo(client, case, monkeypatch):
    _rec, content, maps = _record(case["exam"]["id"])
    v = case["variants"][5]["code"]
    readable = damage(render(content, maps[v], only=set(range(46, 56))), seed=3)
    monkeypatch.setattr(ocr, "_ocr_image_bytes", lambda data, suffix: readable)
    ev = upload(client, case, "photo-blurred.png", png(readable, blur=1.2)).json()
    assert ev["kind"] == "image" and ev["content_type"] == "image/png"
    assert top(ev)["variant_code"] == v and ev["latest"]["outcome"] in ("strong", "moderate")

    # Too blurred: OCR recovers only fragments -> no candidate, never a guess.
    monkeypatch.setattr(ocr, "_ocr_image_bytes", lambda data, suffix: "Wh t i  th  k ne c en rgy\n(A) 5l,9 J\n12")
    ev = upload(client, case, "photo-unreadable.jpg", _jpg()).json()
    res = ev["latest"]["result"]
    assert res["outcome"] == "insufficient" and res["candidates"] == []


def _jpg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (200, 200), "gray").filter(ImageFilter.GaussianBlur(8)).save(buf, "JPEG")
    return buf.getvalue()


def test_insufficient_and_unrelated_evidence_give_no_candidate(client, case):
    _rec, content, maps = _record(case["exam"]["id"])
    v = case["variants"][0]["code"]
    ev = upload(client, case, "two-questions.pdf", text_pdf(render(content, maps[v], only={5, 6}))).json()
    res = ev["latest"]["result"]
    assert res["outcome"] == "insufficient" and res["candidates"] == [] and res["quality"]["questions_identified"] == 2
    unrelated = "\n".join(f"{i}. Which river flows through the imaginary city number {i * 37}?\n(A) North\n(B) South"
                          for i in range(1, 15))
    ev = upload(client, case, "unrelated.pdf", text_pdf(unrelated)).json()
    assert ev["latest"]["outcome"] == "insufficient" and ev["latest"]["result"]["candidates"] == []


def test_weak_evidence_is_inconclusive_not_a_lead(client, case):
    """Question texts of one section with no numbers and no options: every variant fits about as well."""
    _rec, content, maps = _record(case["exam"]["id"])
    order = maps[case["variants"][0]["code"]]
    text = "\n\n".join(content[pos]["text"] for pos, _ in order[9:18])  # one section, stems only
    ev = upload(client, case, "fragments.pdf", text_pdf(text)).json()
    res = ev["latest"]["result"]
    assert res["quality"]["questions_identified"] == 9 and res["quality"]["numbers_read"] == 0
    assert res["outcome"] == "inconclusive" and "no candidate is reported as a lead" in res["outcome_text"]
    assert ev["latest"]["top_label"] == ""
    assert all(row["candidates"] == [] for row in res["questions"])


def test_reviewed_text_is_reanalysed_and_ocr_text_kept(client, case, monkeypatch):
    _rec, content, maps = _record(case["exam"]["id"])
    v = case["variants"][3]["code"]
    monkeypatch.setattr(ocr, "_ocr_image_bytes", lambda data, suffix: "illegible")
    ev = upload(client, case, "scan.png", png("x", blur=6)).json()
    assert ev["latest"]["outcome"] == "insufficient"
    base = f"{FX}/investigations/{case['inv']['id']}/evidence/{ev['id']}"
    corrected = render(content, maps[v], only=set(range(60, 70)))
    r = client.put(f"{base}/review", headers=case["h"], json={"text": corrected})
    assert r.status_code == 200, r.text
    ev2 = r.json()
    assert ev2["ocr_text"] == "illegible" and ev2["reviewed_text"] == corrected
    assert [a["text_source"] for a in ev2["analyses"]] == ["ocr", "reviewed"]
    assert top(ev2)["variant_code"] == v
    again = client.post(f"{base}/analyse", headers=case["h"], json={"source": "ocr"}).json()
    assert len(again["analyses"]) == 3 and again["latest"]["outcome"] == "insufficient"


def test_registry_keeps_discarded_variants_for_historical_investigations(client, case):
    exam = new_exam(client, "Reopened Forensics Exam", centres=3)
    old = client.get(f"{EXAMS}/{exam['id']}/paper/variants").json()
    _rec, content, maps = _record(exam["id"])
    leaked = render(content, maps[old[1]["code"]], only=set(range(1, 10)))
    assert client.post(f"{EXAMS}/{exam['id']}/paper/reopen").status_code == 200
    found = client.get(f"{FX}/registry/lookup?q={old[1]['fingerprint'][:16]}", headers=case["h"]).json()
    assert found and found[0]["status"] == "discarded"
    inv = client.post(f"{FX}/investigations", headers=case["h"],
                      json={"title": "Old draft copy found", "exam_id": exam["id"]}).json()
    ev = client.post(f"{FX}/investigations/{inv['id']}/evidence", headers=case["h"],
                     files={"file": ("old.pdf", text_pdf(leaked))}).json()
    assert top(ev)["variant_code"] == old[1]["code"] and top(ev)["status"] == "discarded"


# ---------------------------------------------------------------- upload validation

def test_evidence_type_and_size_are_validated(client, case, monkeypatch):
    assert upload(client, case, "notes.txt", b"hello").status_code == 415
    assert upload(client, case, "fake.pdf", png("x")).status_code == 415
    assert upload(client, case, "empty.png", b"").status_code in (415, 422)
    monkeypatch.setattr(settings, "evidence_max_mb", 1)
    assert upload(client, case, "big.pdf", b"%PDF-" + b"0" * (1024 * 1024 + 10)).status_code == 413


# ---------------------------------------------------------------- case management, report, audit

def test_notes_status_history_report_and_audit(client, case):
    h, inv = case["h"], case["inv"]["id"]
    base = f"{FX}/investigations/{inv}"
    assert client.post(f"{base}/notes", headers=h, json={"text": "Centre V003 timetable requested."}).status_code == 200
    assert client.patch(base, headers=h, json={"status": "in_review"}).status_code == 200
    assert client.patch(base, headers=h, json={"status": "closed"}).status_code == 422  # reason needed
    assert client.patch(base, headers=h, json={"status": "closed", "reason": "Referred to the board"}).status_code == 200
    assert upload(client, case, "late.pdf", text_pdf("1. late")).status_code == 409
    assert client.post(f"{base}/notes", headers=h, json={"text": "after close"}).status_code == 409

    detail = client.get(base, headers=h).json()
    kinds = {e["kind"] for e in detail["history"]}
    assert {"created", "evidence", "analysis", "note", "status", "file", "review"} <= kinds
    assert detail["status"] == "closed" and detail["closed_at"]

    r = client.get(f"{base}/report.pdf", headers=h)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    with pymupdf.open("pdf", r.content) as doc:
        text = " ".join(p.get_text() for p in doc)
    assert "not proof" in text and case["inv"]["code"] in text and "Referred to the board" in text

    with SessionLocal() as db:
        actions = set(db.scalars(select(AuditLog.action).where(AuditLog.category == "forensics")))
    assert {"Investigation opened", "Leak evidence uploaded", "Leak evidence analysed", "Leak evidence file accessed",
            "Investigation viewed", "Investigation report exported", "Paper DNA registry lookup",
            "Paper DNA registry verified", "Investigation status changed"} <= actions
