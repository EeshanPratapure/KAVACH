"""Turn raw text (from OCR or a PDF text layer) into candidate MCQs for human review.

Recognises common layouts:
    1. Question text ...            Q1) / Q.1 / Question 1:
    A) option   (a) option   A. option   a) option
    Answer: B   Ans: (b)   Correct answer - b
Anything it cannot read confidently is returned with warnings; nothing is saved here.
"""

import re

from schemas.questions import ParsedQuestion

_Q_START = re.compile(r"^\s*(?:q(?:uestion)?\s*\.?\s*)?(\d{1,3})\s*[.):\-]\s+(.*)$", re.IGNORECASE)
_OPTION = re.compile(r"^\s*[(\[]?([a-dA-D])[)\].:]\s*(.+)$")
_INLINE_OPTIONS = re.compile(r"[(\[]?([a-dA-D])[)\]]\s*(.+?)(?=\s+[(\[]?[a-dA-D][)\]]\s|$)")
_ANSWER = re.compile(r"^\s*(?:correct\s+)?(?:ans(?:wer)?)\s*[:.\-–]?\s*[(\[]?([a-dA-D])\b", re.IGNORECASE)


def parse_mcqs(text: str) -> list[ParsedQuestion]:
    blocks: list[dict] = []
    current: dict | None = None

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        answer = _ANSWER.match(line)
        if answer and current is not None:
            current["answer"] = "abcd".index(answer.group(1).lower())
            continue
        option = _OPTION.match(line)
        if option and current is not None and len(current["options"]) < 4:
            # A line like "a) 12 b) 15 c) 18 d) 21" holds several options.
            inline = _INLINE_OPTIONS.findall(line)
            if len(inline) > 1:
                current["options"].extend(o.strip() for _, o in inline)
            else:
                current["options"].append(option.group(2).strip())
            continue
        start = _Q_START.match(line)
        if start and (current is None or current["options"]):
            current = {"text": [start.group(2).strip()], "options": [], "answer": None}
            blocks.append(current)
            continue
        if current is None:
            continue
        if current["options"]:
            current["options"][-1] += " " + line  # wrapped option text
        else:
            current["text"].append(line)  # wrapped question text

    results: list[ParsedQuestion] = []
    for b in blocks:
        warnings: list[str] = []
        options = b["options"][:4]
        if len(b["options"]) > 4:
            warnings.append("More than four options found; only the first four were kept.")
        while len(options) < 4:
            options.append("")
        if any(not o for o in options):
            warnings.append("Fewer than four options were recognised — fill in the missing ones.")
        if b["answer"] is None:
            warnings.append("No answer key found — choose the correct option before saving.")
        results.append(ParsedQuestion(
            text=" ".join(b["text"]).strip(), options=options, correct_index=b["answer"], warnings=warnings,
        ))
    return results
