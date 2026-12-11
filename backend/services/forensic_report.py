"""Forensic investigation report (PDF) — Phase 9.

Plain, printable summary of one investigation: the evidence (file hashes, OCR method), the latest
matching run per evidence file with its score breakdown, investigator notes and the case history.
Every page says that results are investigative leads, not proof.
"""

import io
from datetime import datetime, timezone
from html import escape

import pymupdf

from services.forensics import DISCLAIMER

CSS = """
body { font-family: sans-serif; font-size: 9pt; color: #111; }
h1 { font-size: 15pt; margin: 0 0 2pt 0; }
h2 { font-size: 11pt; margin: 12pt 0 4pt 0; padding: 3pt 5pt; background-color: #eceff3; }
h3 { font-size: 9.5pt; margin: 8pt 0 3pt 0; }
p { margin: 0 0 3pt 0; }
.brand { font-size: 7.5pt; color: #555; letter-spacing: 1pt; }
.warn { color: #8a0016; font-weight: bold; border: 1px solid #b00020; padding: 4pt; margin: 6pt 0; }
.small { font-size: 7.5pt; color: #444; }
.mono { font-family: monospace; font-size: 7.5pt; }
table { width: 100%; border-collapse: collapse; margin: 2pt 0 4pt 0; }
td, th { border: 1px solid #bbb; padding: 2pt 4pt; font-size: 7.8pt; text-align: left; vertical-align: top; }
th { background-color: #eceff3; }
"""

OUTCOME = {"strong": "Strong lead", "moderate": "Moderate lead", "inconclusive": "Inconclusive — no lead",
           "insufficient": "Insufficient evidence — no candidate"}


def _when(dt: datetime | None) -> str:
    if dt is None:
        return "—"
    dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
    return dt.astimezone(timezone.utc).strftime("%d %b %Y, %H:%M UTC")


def _table(head: list[str], rows: list[list[str]]) -> str:
    th = "".join(f"<th>{escape(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><tr>{th}</tr>{body}</table>"


def _yn(v) -> str:
    return "—" if v is None else ("match" if v else "MISMATCH")


def _analysis_html(a) -> str:
    r = a.result
    q = r.get("quality", {})
    parts = [f"<h3>Run {a.run_no} · {escape(OUTCOME.get(a.outcome, a.outcome))} · "
             f"{escape(a.text_source)} text · {_when(a.created_at)} by {escape(a.created_by)}</h3>",
             f"<p>{escape(r.get('outcome_text', ''))}</p>"]
    paper = r.get("paper")
    if paper:
        parts.append(f"<p>Compared with <b>{escape(paper['paper_code'])}</b> v{paper['version']} "
                     f"({escape(paper['exam_code'])} · {escape(paper['exam_name'])}), "
                     f"{r.get('candidates_considered', 0)} registered copies (variants + master).</p>")
    parts.append(_table(["Text chars", "Questions identified", "Numbers read", "Options (full / partial)",
                         "Ambiguous dropped"],
                        [[q.get("characters", 0), q.get("questions_identified", 0), q.get("numbers_read", 0),
                          f"{q.get('options_full', 0)} / {q.get('options_partial', 0)}",
                          q.get("ambiguous_dropped", 0)]]))
    cands = r.get("candidates") or []
    if cands:
        parts.append(f"<p>Margin over the runner-up: <b>{r.get('margin_bits', 0)} bits</b> "
                     "(each bit doubles the likelihood ratio).</p>")
        parts.append(_table(
            ["#", "Copy", "Centre", "Score (bits)", "Sequence (match / mismatch)", "Option order (match / mismatch)"],
            [[c["rank"], c["variant_code"], f"{c['centre']['code']} {c['centre']['name']}", c["score_bits"],
              f"{c['sequence']['matches']} / {c['sequence']['mismatches']} ({c['sequence']['bits']} bits)",
              f"{c['options']['matches']} / {c['options']['mismatches']} ({c['options']['bits']} bits)"]
             for c in cands[:5]]))
    rows = r.get("questions") or []
    if rows and rows[0].get("candidates"):
        parts.append("<p class='small'>Evidence questions against the top-ranked copy:</p>")
        parts.append(_table(
            ["Ev.", "Printed no.", "Master Q", "Top copy position", "Sequence", "Option order seen / top copy", "Options"],
            [[x["evidence_index"], x["evidence_number"] or "—", f"{x['master_position']} ({x['master_code']})",
              x["candidates"][0]["position"], _yn(x["candidates"][0]["sequence_match"]),
              f"{x['options_seen'] or '—'} / {x['candidates'][0]['option_order']}",
              _yn(x["candidates"][0]["options_match"])] for x in rows[:60]]))
    pi = r.get("printed_identifiers") or {}
    printed = ", ".join(pi.get("variant_codes", []) + pi.get("centre_codes", []))
    if printed:
        parts.append(f"<p class='small'>Printed codes seen (not scored): {escape(printed)}</p>")
    for n in r.get("notes", []):
        parts.append(f"<p class='small'>• {escape(n)}</p>")
    return "".join(parts)


def build(inv, exam_label: str, evidence: list, history: list, exported_by: str) -> bytes:
    blocks = [
        "<p class='brand'>KAVACH · FORENSIC LEAK INVESTIGATION · RESTRICTED</p>"
        f"<h1>{escape(inv.code)} — {escape(inv.title)}</h1>",
        f"<p class='warn'>{escape(DISCLAIMER)}</p>",
        _table(["Status", "Exam scope", "Opened", "Opened by", "Exported", "Exported by"],
               [[inv.status.replace("_", " "), exam_label or "All registered papers", _when(inv.created_at),
                 inv.created_by, _when(datetime.now(timezone.utc)), exported_by]]),
    ]
    if inv.description:
        blocks.append(f"<p>{escape(inv.description)}</p>")
    blocks.append("<h2>Evidence</h2>")
    if not evidence:
        blocks.append("<p>No evidence uploaded.</p>")
    for ev in evidence:
        blocks.append(
            f"<h3>{escape(ev.filename)}</h3>"
            + _table(["Type", "Size", "Pages", "Text extraction", "Uploaded"],
                     [[ev.kind, f"{ev.size:,} bytes", ev.pages, ev.ocr_method or "—",
                       f"{_when(ev.uploaded_at)} by {ev.uploaded_by}"]])
            + f"<p class='mono'>SHA-256 {escape(ev.sha256)}</p>"
            + (f"<p class='small'>Text corrected by {escape(ev.reviewed_by or '')} on {_when(ev.reviewed_at)}.</p>"
               if ev.reviewed_text else "")
            + "".join(f"<p class='small'>OCR: {escape(w)}</p>" for w in (ev.ocr_warnings or [])))
        if ev.analyses:
            blocks.append(_analysis_html(ev.analyses[-1]))
            if len(ev.analyses) > 1:
                blocks.append("<p class='small'>Earlier runs: " + escape("; ".join(
                    f"run {a.run_no} {OUTCOME.get(a.outcome, a.outcome)} ({a.text_source})" for a in ev.analyses[:-1]))
                    + "</p>")
    notes = [h for h in history if h.kind == "note"]
    blocks.append("<h2>Investigator notes</h2>")
    blocks.append(_table(["When", "By", "Note"], [[_when(n.at), n.actor, n.text] for n in notes])
                  if notes else "<p>No notes.</p>")
    blocks.append("<h2>Case history</h2>")
    blocks.append(_table(["When", "By", "Event"], [[_when(h.at), h.actor, h.text] for h in history]))
    blocks.append("<h2>Method</h2><p class='small'>Questions are located in the evidence text by fuzzy "
                  "matching against the registered master paper (question text confirmed by its options). For "
                  "each located question, two independent signals are compared with every registered copy: the "
                  "printed question number (or the relative order of questions in a section when numbers are "
                  "unreadable) and the order of the options. Each observation adds or subtracts log2 "
                  "likelihood-ratio bits against a randomly shuffled variant, allowing a 5% error rate for OCR "
                  "mistakes. A lead is reported only when the top copy is clearly ahead of the runner-up; with "
                  "fewer than 3 identified questions no candidate is reported. Printed codes are never scored.</p>")
    return _render(blocks, inv.code)


def _render(blocks: list[str], code: str) -> bytes:
    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    page = pymupdf.paper_rect("a4")
    body = page + (40, 50, -40, -46)
    story = pymupdf.Story(html="<body>" + "".join(blocks) + "</body>", user_css=CSS)
    more = True
    while more:
        dev = writer.begin_page(page)
        more, _ = story.place(body)
        story.draw(dev)
        writer.end_page()
    writer.close()
    doc = pymupdf.open("pdf", buf.getvalue())
    total = doc.page_count
    for i, pg in enumerate(doc, start=1):
        w, h = pg.rect.width, pg.rect.height
        pg.insert_text((40, 30), f"KAVACH  |  {code}  |  RESTRICTED - investigative leads, not proof",
                       fontsize=7, fontname="helv", color=(0.69, 0, 0.13))
        right = f"Page {i} of {total}"
        pg.insert_text((w - 40 - pymupdf.get_text_length(right, "helv", 7), h - 24), right,
                       fontsize=7, fontname="helv", color=(0.35, 0.35, 0.35))
    doc.set_metadata({"title": f"KAVACH investigation {code}", "creator": "KAVACH", "producer": "KAVACH"})
    out = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return out
