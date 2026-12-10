"""PDF export (Phase 5) with PyMuPDF's HTML layout engine (no extra dependency).

Two kinds of document, built by separate functions so they can't be mixed up:
- question papers (candidate-facing) take `PaperSection`s, which have NO answer fields at all;
- answer keys take `KeyRow`s and are stamped RESTRICTED on every page.
MuPDF's built-in fonts (with Noto fallback) cover ₹, sub/superscripts, Greek letters etc.
"""

import io
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html import escape

import pymupdf

LETTERS = "ABCD"

DEFAULT_INSTRUCTIONS = [
    "This paper has 90 multiple-choice questions in 10 sections of 9 questions each.",
    "Every question has four options and exactly one correct answer. Mark one option per question "
    "on the answer sheet.",
    "Write your name and roll number in the boxes below before you begin.",
    "Electronic devices are not allowed unless the invigilator permits them.",
    "Do not copy, photograph or take away any part of this paper. Every paper carries a unique "
    "identity that can be traced to its examination centre.",
]


@dataclass
class PaperQuestionView:
    number: int
    text: str
    options: list[str]  # already in the order this paper prints them


@dataclass
class PaperSection:
    title: str
    questions: list[PaperQuestionView] = field(default_factory=list)


@dataclass
class KeyRow:
    number: int
    letter: str
    answer_text: str
    topic: str
    reference: str  # e.g. master question code, or "Master Q37" for a variant
    explanation: str = ""


@dataclass
class Header:
    exam_name: str
    exam_id: str
    paper_id: str
    exam_date: datetime
    duration_minutes: int
    centre: str = ""  # "KV-DEL-001 · Public School, New Delhi" for a centre variant
    copy_label: str = ""  # e.g. "MASTER COPY — NOT FOR CANDIDATES"
    draft: bool = False


CSS = """
body { font-family: sans-serif; font-size: 10pt; color: #111; }
h1 { font-size: 16pt; margin: 0 0 2pt 0; }
h2 { font-size: 11.5pt; margin: 14pt 0 6pt 0; padding: 4pt 6pt; background-color: #eceff3; }
.brand { font-size: 8pt; color: #555; letter-spacing: 1pt; margin: 0 0 6pt 0; }
.label { font-size: 8pt; color: #555; }
.meta td { padding: 2pt 10pt 2pt 0; font-size: 9pt; }
.boxes { width: 100%; border-collapse: collapse; margin: 8pt 0 0 0; }
.boxes td { border: 1px solid #888; padding: 6pt 6pt 18pt 6pt; width: 50%; font-size: 8pt; color: #555; }
.instructions { font-size: 9pt; margin: 4pt 0 0 0; }
.q { margin: 0; }
.qtext { margin: 0 0 3pt 0; }
.opt { margin: 0 0 1pt 14pt; }
.restricted { color: #b00020; font-weight: bold; font-size: 9pt; margin: 0 0 6pt 0; }
.key { width: 100%; border-collapse: collapse; }
.key td, .key th { border: 1px solid #bbb; padding: 3pt 5pt; font-size: 8.5pt; text-align: left; vertical-align: top; }
.key th { background-color: #eceff3; }
.small { font-size: 8pt; color: #444; }
"""


def _when(dt: datetime) -> str:
    dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
    return dt.astimezone(timezone.utc).strftime("%d %b %Y, %H:%M UTC")


def _header_html(h: Header) -> str:
    rows = [("Exam ID", h.exam_id), ("Paper ID", h.paper_id)]
    if h.centre:
        rows.append(("Centre", h.centre))
    rows += [("Date", _when(h.exam_date)), ("Duration", f"{h.duration_minutes} minutes"),
             ("Questions", "90")]
    cells = "".join(f"<tr><td class='label'>{escape(k)}</td><td><b>{escape(v)}</b></td></tr>" for k, v in rows)
    return (f"<p class='brand'>KAVACH · CONFIDENTIAL EXAMINATION</p><h1>{escape(h.exam_name)}</h1>"
            f"<table class='meta'>{cells}</table>")


def _render(blocks: list[str], h: Header, *, restricted: bool) -> bytes:
    """Lay out `blocks` top to bottom. A block that doesn't fit in the space left on a page starts
    on a new page, so a question is never split from its options (MuPDF ignores CSS page breaks).
    Only a block taller than a whole page (the answer-key table) flows across pages."""
    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    page = pymupdf.paper_rect("a4")
    body = page + (48, 56, -48, -52)
    dev = writer.begin_page(page)
    y = body.y0
    for html in blocks:
        story = pymupdf.Story(html=f"<body>{html}</body>", user_css=CSS)
        more, filled = story.place(pymupdf.Rect(body.x0, y, body.x1, body.y1))
        # Doesn't fit here but would fit on an empty page -> move it whole to the next page.
        if more and y > body.y0 and not pymupdf.Story(html=f"<body>{html}</body>", user_css=CSS).place(body)[0]:
            writer.end_page()
            dev = writer.begin_page(page)
            story = pymupdf.Story(html=f"<body>{html}</body>", user_css=CSS)
            more, filled = story.place(body)
        story.draw(dev)
        while more:
            writer.end_page()
            dev = writer.begin_page(page)
            more, filled = story.place(body)
            story.draw(dev)
        y = pymupdf.Rect(filled).y1 + 6
    writer.end_page()
    writer.close()

    # Running header and footer on every page (ASCII-only text with a built-in font).
    doc = pymupdf.open("pdf", buf.getvalue())
    total = doc.page_count
    left = f"KAVACH  |  {h.exam_id}  |  Paper ID {h.paper_id}"
    note = "RESTRICTED - ANSWER KEY - authorised examination staff only" if restricted else \
        "CONFIDENTIAL - do not copy or distribute"
    for i, pg in enumerate(doc, start=1):
        w = pg.rect.width
        pg.insert_text((48, 34), left, fontsize=7.5, fontname="helv", color=(0.35, 0.35, 0.35))
        if h.copy_label or h.draft:
            label = "DRAFT - NOT FOR USE" if h.draft else h.copy_label
            pg.insert_text((w - 48 - pymupdf.get_text_length(label, "hebo", 7.5), 34), label,
                           fontsize=7.5, fontname="hebo", color=(0.69, 0, 0.13))
        pg.draw_line((48, 40), (w - 48, 40), color=(0.8, 0.8, 0.8), width=0.5)
        pg.insert_text((48, pg.rect.height - 28), note, fontsize=7.5, fontname="helv",
                       color=(0.69, 0, 0.13) if restricted else (0.35, 0.35, 0.35))
        right = f"Page {i} of {total}"
        pg.insert_text((w - 48 - pymupdf.get_text_length(right, "helv", 7.5), pg.rect.height - 28), right,
                       fontsize=7.5, fontname="helv", color=(0.35, 0.35, 0.35))
        if h.draft:
            centre = pymupdf.Point(w / 2, pg.rect.height / 2)
            pg.insert_text((w / 2 - 150, pg.rect.height / 2), "DRAFT", fontsize=110, fontname="hebo",
                           color=(0.8, 0.1, 0.1), fill_opacity=0.08, morph=(centre, pymupdf.Matrix(-35)))
    doc.set_metadata({"title": f"{h.exam_name} - {h.paper_id}", "creator": "KAVACH", "producer": "KAVACH"})
    out = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return out


def question_paper_pdf(h: Header, sections: list[PaperSection], instructions: list[str]) -> bytes:
    """Candidate-facing paper. Receives no answers or explanations by construction."""
    blocks = [_header_html(h) + "<table class='boxes'><tr><td>Candidate name</td><td>Roll number</td></tr></table>"]
    if instructions:
        items = "".join(f"<li>{escape(line)}</li>" for line in instructions)
        blocks.append(f"<h2>Instructions</h2><ol class='instructions'>{items}</ol>")
    for sec in sections:
        for i, q in enumerate(sec.questions):
            opts = "".join(f"<p class='opt'>({LETTERS[j]}) {escape(o)}</p>" for j, o in enumerate(q.options))
            heading = f"<h2>{escape(sec.title)}</h2>" if i == 0 else ""
            blocks.append(f"{heading}<div class='q'><p class='qtext'><b>{q.number}.</b> {escape(q.text)}</p>{opts}</div>")
    return _render(blocks, h, restricted=False)


def answer_key_pdf(h: Header, rows: list[KeyRow], *, explanations: bool) -> bytes:
    parts = [_header_html(h) +
             "<p class='restricted'>RESTRICTED — ANSWER KEY. Keep separate from question papers. "
             "Authorised examination staff only.</p>"]
    head = "<tr><th>Q</th><th>Answer</th><th>Topic</th><th>Reference</th>" + \
           ("<th>Explanation</th>" if explanations else "") + "</tr>"
    body = "".join(
        f"<tr><td>{r.number}</td><td><b>{r.letter}</b> <span class='small'>{escape(r.answer_text)}</span></td>"
        f"<td>{escape(r.topic)}</td><td>{escape(r.reference)}</td>"
        + (f"<td class='small'>{escape(r.explanation)}</td>" if explanations else "") + "</tr>"
        for r in rows)
    parts.append(f"<table class='key'>{head}{body}</table>")
    return _render(parts, h, restricted=True)
