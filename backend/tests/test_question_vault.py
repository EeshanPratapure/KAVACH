"""Phase 3 — Question Vault API tests (run: python -m pytest -q from backend/)."""

import io

import pytest

from config import settings
from services import gemini

TOPIC = 1
SETTER = 1
OPTS = ["Mercury", "Venus", "Mars", "Jupiter"]


def make(client, text, **extra):
    body = {"text": text, "options": OPTS, "correct_index": 2, "difficulty": "easy",
            "topic_id": TOPIC, "setter_id": SETTER, "subtopic": "Astronomy", "explanation": "Iron oxide."}
    body.update(extra)
    return client.post("/api/questions", json=body)


# ---------- statistics, topics, setters ----------

def test_seed_statistics(client):
    s = client.get("/api/questions/stats").json()
    assert s["total"] == 3000
    assert s["approved"] + s["pending"] + s["rejected"] + s["draft"] == 3000
    assert s["eligible_for_paper"] <= s["approved"]


def test_topics_and_setters(client):
    topics = client.get("/api/topics").json()
    assert len(topics) == 10 and all(t["target"] == 300 for t in topics)
    setters = client.get("/api/setters").json()
    assert len(setters) == 40 and all(s["quota"] == 75 for s in setters)
    assert sum(s["submitted"] for s in setters) == 3000


def test_topic_is_configurable(client):
    original = client.get("/api/topics").json()[0]
    r = client.patch(f"/api/topics/{original['id']}", json={"description": "Edited in test"})
    assert r.status_code == 200 and r.json()["description"] == "Edited in test"
    other = client.get("/api/topics").json()[1]["name"]
    assert client.patch(f"/api/topics/{original['id']}", json={"name": other}).status_code == 409
    client.patch(f"/api/topics/{original['id']}", json={"description": original["description"]})


# ---------- manual creation, validation, editing, deletion ----------

def test_create_draft_and_persist(client):
    r = make(client, "Which planet in our solar system is known as the Red Planet?")
    assert r.status_code == 201, r.text
    q = r.json()
    assert q["status"] == "draft" and q["source"] == "manual" and q["duplicate"]["status"] == "none"
    assert q["code"].endswith("-0301")
    again = client.get(f"/api/questions/{q['id']}").json()
    assert again["text"] == q["text"] and again["options"] == OPTS and again["subtopic"] == "Astronomy"


@pytest.mark.parametrize("bad", [
    {"options": ["a", "b", "c"]},
    {"options": ["Same", "same", "Other", "Another"]},
    {"options": ["a", "b", "", "d"]},
    {"correct_index": 4},
    {"text": "Too short"},
    {"difficulty": "extreme"},
    {"topic_id": 999},
    {"status": "approved"},  # saving can never approve
])
def test_validation(client, bad):
    bad = dict(bad)
    text = bad.pop("text", "A perfectly reasonable question text for validation?")
    r = make(client, text, **bad)
    assert r.status_code == 422, r.text


def test_edit_and_reapproval_rule(client):
    q = make(client, "Which gas do plants absorb from the atmosphere for photosynthesis?",
             options=["Oxygen", "Carbon dioxide", "Nitrogen", "Helium"], correct_index=1).json()
    r = client.patch(f"/api/questions/{q['id']}", json={"explanation": "Plants take in CO2."})
    assert r.status_code == 200 and r.json()["updated_at"]
    client.post("/api/questions/review", json={"ids": [q["id"]], "action": "submit"})
    client.post("/api/questions/review", json={"ids": [q["id"]], "action": "approve"})
    edited = client.patch(f"/api/questions/{q['id']}", json={"difficulty": "medium"}).json()
    assert edited["status"] == "pending"  # an edited approved question must be reviewed again


def test_delete_rules(client):
    q = make(client, "Which is the largest ocean on Earth by surface area?",
             options=["Atlantic", "Indian", "Pacific", "Arctic"]).json()
    client.post("/api/questions/review", json={"ids": [q["id"]], "action": "submit"})
    client.post("/api/questions/review", json={"ids": [q["id"]], "action": "approve"})
    assert client.delete(f"/api/questions/{q['id']}").status_code == 409
    client.post("/api/questions/review", json={"ids": [q["id"]], "action": "reject", "note": "retired"})
    assert client.delete(f"/api/questions/{q['id']}").status_code == 204
    assert client.get(f"/api/questions/{q['id']}").status_code == 404


# ---------- review workflow & duplicates ----------

def test_review_workflow(client):
    q = make(client, "How many sides does a regular hexagon have in total?",
             options=["Five", "Six", "Seven", "Eight"], correct_index=1).json()
    before = client.get("/api/questions/stats").json()["eligible_for_paper"]
    r = client.post("/api/questions/review", json={"ids": [q["id"]], "action": "approve"}).json()
    assert r["skipped"][0]["reason"].startswith("cannot approve")  # drafts must be submitted first
    assert client.post("/api/questions/review", json={"ids": [q["id"]], "action": "reject"}).status_code == 422
    client.post("/api/questions/review", json={"ids": [q["id"]], "action": "submit"})
    r = client.post("/api/questions/review", json={"ids": [q["id"]], "action": "approve"}).json()
    assert r["updated"][0]["status"] == "approved" and r["updated"][0]["reviewed_at"]
    assert client.get("/api/questions/stats").json()["eligible_for_paper"] == before + 1


def test_exact_duplicate_is_flagged_not_deleted(client):
    original = client.get("/api/questions", params={"status": "approved", "page_size": 1}).json()["items"][0]
    r = client.post("/api/questions", json={
        "text": original["text"].upper(), "options": original["options"],
        "correct_index": original["correct_index"], "difficulty": "easy",
        "topic_id": original["topic"]["id"], "setter_id": SETTER, "status": "pending"})
    dup = r.json()
    assert dup["duplicate"] == {"status": "suspected", "kind": "exact", "of_id": original["id"],
                                "of_code": original["code"], "score": 100}
    assert client.get(f"/api/questions/{original['id']}").status_code == 200  # original untouched
    # A suspected duplicate cannot be approved until a reviewer clears the flag.
    r = client.post("/api/questions/review", json={"ids": [dup["id"]], "action": "approve"}).json()
    assert "duplicate" in r["skipped"][0]["reason"]
    client.post("/api/questions/review", json={"ids": [dup["id"]], "action": "clear_duplicate"})
    r = client.post("/api/questions/review", json={"ids": [dup["id"]], "action": "approve"}).json()
    assert r["updated"][0]["status"] == "approved"


def test_similar_duplicate(client):
    base = make(client, "Which metal is liquid at normal room temperature and pressure?",
                options=["Iron", "Mercury", "Copper", "Silver"], correct_index=1).json()
    reworded = make(client, "Which metal is a liquid at normal room temperature and pressure?",
                    options=["Mercury", "Iron", "Silver", "Copper"], correct_index=0).json()
    assert reworded["duplicate"]["kind"] == "similar" and reworded["duplicate"]["of_id"] == base["id"]
    # Same wording, different answer -> a different question, not flagged.
    other = make(client, "Which metal is solid at normal room temperature and pressure?",
                 options=["Iron", "Mercury", "Gallium", "Caesium"], correct_index=0).json()
    assert other["duplicate"]["status"] == "none"
    listed = client.get("/api/questions", params={"duplicates": True, "page_size": 100}).json()
    assert reworded["id"] in {i["id"] for i in listed["items"]}


def test_scan_bank(client):
    r = client.post("/api/questions/scan-duplicates").json()
    assert r["checked"] >= 3000 and r["suspected_total"] >= r["newly_flagged"]
    again = client.post("/api/questions/scan-duplicates").json()
    assert again["newly_flagged"] == 0  # idempotent


# ---------- listing ----------

def test_list_filter_sort_search(client):
    page = client.get("/api/questions", params={"status": "pending", "difficulty": "hard",
                                                "sort": "code", "order": "asc", "page_size": 10}).json()
    assert page["page_size"] == 10 and all(i["status"] == "pending" and i["difficulty"] == "hard"
                                           for i in page["items"])
    codes = [i["code"] for i in page["items"]]
    assert codes == sorted(codes)
    hit = client.get("/api/questions", params={"search": "Red Planet"}).json()
    assert hit["total"] >= 1
    assert client.get("/api/questions", params={"sort": "nonsense"}).status_code == 422


# ---------- Gemini ----------

def test_generate_without_key_is_an_error_not_fake_data(client):
    r = client.post("/api/questions/generate", json={"topic_id": TOPIC, "setter_id": SETTER,
                                                     "difficulty": "easy", "count": 10})
    assert r.status_code == 503 and "GEMINI_API_KEY" in r.json()["detail"]
    assert client.get("/api/questions/ai-status").json()["configured"] is False


def test_generate_count_limits(client):
    for count in (9, 21):
        r = client.post("/api/questions/generate", json={"topic_id": TOPIC, "setter_id": SETTER,
                                                         "difficulty": "easy", "count": count})
        assert r.status_code == 422


@pytest.mark.parametrize("code,status,message,expected_status,expected_text", [
    (400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key.", 502, "API key"),
    (429, "RESOURCE_EXHAUSTED", "Quota exceeded", 429, "quota"),
    (404, "NOT_FOUND", "models/x is not found", 502, "not found"),
    (503, "UNAVAILABLE", "overloaded", 502, "temporarily unavailable"),
])
def test_gemini_error_mapping(client, monkeypatch, code, status, message, expected_status, expected_text):
    """The SDK client is replaced only to simulate API failures; no question is ever fabricated."""
    from google.genai import errors

    class FailingModels:
        def generate_content(self, **_):
            raise errors.APIError(code, {"error": {"code": code, "status": status, "message": message}})

    class FailingClient:
        def __init__(self, **_):
            self.models = FailingModels()

    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(gemini.genai, "Client", FailingClient)
    before = client.get("/api/questions/stats").json()["total"]
    r = client.post("/api/questions/generate", json={"topic_id": TOPIC, "setter_id": SETTER,
                                                     "difficulty": "easy", "count": 10})
    assert r.status_code == expected_status
    assert expected_text.lower() in r.json()["detail"].lower()
    assert client.get("/api/questions/stats").json()["total"] == before  # nothing saved


def test_generated_questions_are_validated_and_saved_as_drafts(client, monkeypatch):
    def fake_generate(*_args, **_kwargs):  # stands in for the SDK response in this test only
        good = [gemini.GeneratedMCQ(question=f"Test-generated question number {i} about rivers?",
                                    options=[f"A{i}", f"B{i}", f"C{i}", f"D{i}"], correct_index=i % 4,
                                    explanation="Because.", subtopic="Rivers") for i in range(10)]
        bad = gemini.GeneratedMCQ(question="Malformed question with three options?", options=["x", "y", "z"],
                                  correct_index=0, explanation="", subtopic="")
        return good + [bad]

    monkeypatch.setattr(gemini, "generate", fake_generate)
    r = client.post("/api/questions/generate", json={"topic_id": TOPIC, "setter_id": SETTER,
                                                     "difficulty": "medium", "count": 11})
    assert r.status_code == 201, r.text
    body = r.json()
    assert len(body["created"]) == 10 and len(body["rejected"]) == 1
    assert all(q["status"] == "draft" and q["source"] == "ai" for q in body["created"])


# ---------- OCR / parsing ----------

SAMPLE = """1. What is the value of 12 x 12?
A) 124
B) 144
C) 148
D) 154
Answer: B
Q2) Which river is the longest in India?
(a) Godavari (b) Ganga (c) Krishna (d) Yamuna
Ans: (b)
3. A question whose answer key is missing
a. one
b. two
c. three
d. four
"""


def test_parser():
    from services.mcq_parser import parse_mcqs

    qs = parse_mcqs(SAMPLE)
    assert len(qs) == 3
    assert qs[0].options == ["124", "144", "148", "154"] and qs[0].correct_index == 1
    assert qs[1].options == ["Godavari", "Ganga", "Krishna", "Yamuna"] and qs[1].correct_index == 1
    assert qs[2].correct_index is None and qs[2].warnings


def _pdf_bytes(text: str) -> bytes:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), text, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def test_pdf_text_layer_upload(client):
    r = client.post("/api/questions/ocr", files={"file": ("paper.pdf", _pdf_bytes(SAMPLE), "application/pdf")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["kind"] == "pdf" and body["method"] == "pdf text layer" and len(body["sha256"]) == 64
    assert len(body["candidates"]) == 3 and body["candidates"][0]["correct_index"] == 1


def test_ocr_saves_only_as_draft_or_pending(client):
    item = {"text": "Imported: what is the value of 12 x 12 here?", "options": ["124", "144", "148", "154"],
            "correct_index": 1, "difficulty": "easy", "topic_id": TOPIC, "setter_id": SETTER, "source": "ocr"}
    r = client.post("/api/questions/bulk", json={"items": [item]})
    assert r.status_code == 201 and r.json()["created"][0]["status"] == "draft"
    assert client.post("/api/questions/bulk", json={"items": [{**item, "status": "approved"}]}).status_code == 422


@pytest.mark.parametrize("name,data,status", [
    ("notes.txt", b"hello", 415),
    ("fake.pdf", b"\x89PNG\r\n\x1a\nnot a pdf", 415),
    ("fake.png", b"%PDF-1.7 not a png", 415),
    ("empty.pdf", b"", 422),
    ("broken.pdf", b"%PDF-1.7 garbage", 422),
])
def test_upload_validation(client, name, data, status):
    assert client.post("/api/questions/ocr", files={"file": (name, data)}).status_code == status


def test_upload_size_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "upload_max_mb", 1)
    big = b"%PDF-1.7\n" + b"0" * (1024 * 1024 + 10)
    assert client.post("/api/questions/ocr", files={"file": ("big.pdf", big)}).status_code == 413


def test_image_ocr_with_paddle(client):
    from services.ocr import ocr_status

    if not ocr_status()[0]:
        pytest.skip("PaddleOCR not installed")
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (900, 260), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 30)
    except OSError:
        font = ImageFont.load_default()
    for i, line in enumerate(["1. What is 7 x 8?", "A) 54", "B) 56", "C) 58", "D) 64", "Answer: B"][:6]):
        draw.text((20, 10 + i * 40), line, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    r = client.post("/api/questions/ocr", files={"file": ("scan.png", buf.getvalue(), "image/png")})
    assert r.status_code == 200, r.text
    assert "7" in r.json()["text"] and r.json()["method"] == "paddleocr"


# ---------- earlier phases still work ----------

def test_dashboard_and_audit_chain_still_ok(client):
    dash = client.get("/api/dashboard/summary").json()
    stats = client.get("/api/questions/stats").json()
    assert dash["questions"]["total"] == stats["total"] - stats["draft"]  # drafts are not submissions
    health = client.get("/api/health").json()
    assert health["status"] == "ok" and health["audit_chain_intact"] is True
