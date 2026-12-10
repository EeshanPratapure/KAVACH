"""Gemini question generation through the official google-genai SDK.

The API key is read from backend/.env (GEMINI_API_KEY) and never leaves the backend.
There is NO fallback: if Gemini is not configured or the call fails, the caller gets a clear
error — the app never invents "AI" questions.
"""

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, Field

from config import settings

try:  # imported lazily so the API still starts if the SDK is missing
    from google import genai
    from google.genai import errors as genai_errors
    from google.genai import types as genai_types
except ImportError:  # pragma: no cover
    genai = None


class GeneratedMCQ(BaseModel):
    """The JSON shape Gemini must return (enforced with a response schema)."""

    question: str = Field(description="The question stem. Self-contained, no answer hints.")
    options: list[str] = Field(description="Exactly four distinct answer options, without A/B/C/D prefixes.")
    correct_index: int = Field(description="0-based index (0-3) of the single correct option.")
    explanation: str = Field(description="One or two sentences explaining why the answer is correct.")
    subtopic: str = Field(description="A short subtopic label within the topic.")


def is_configured() -> bool:
    return genai is not None and bool(settings.gemini_api_key.strip())


def _prompt(topic_name: str, topic_desc: str, subtopic: str, difficulty: str, count: int,
            instructions: str, avoid: list[str]) -> str:
    lines = [
        "You are an experienced setter of multiple-choice questions for a national aptitude examination.",
        f"Write exactly {count} NEW multiple-choice questions.",
        f"Topic: {topic_name}" + (f" — {topic_desc}" if topic_desc else ""),
    ]
    if subtopic:
        lines.append(f"Subtopic: {subtopic}")
    lines += [
        f"Difficulty: {difficulty} (easy = one step; medium = two or three steps; hard = multi-step reasoning).",
        "Rules:",
        "- Each question has exactly four distinct options and exactly one correct answer.",
        "- Do not prefix options with letters or numbers.",
        "- Questions must be factually correct, unambiguous and answerable without images.",
        "- Use Indian English and metric units; use ₹ for currency where relevant.",
        "- Do not repeat or lightly reword any question in this batch or in the list below.",
    ]
    if instructions:
        lines.append(f"Additional instructions from the examination controller: {instructions}")
    if avoid:
        lines.append("Existing questions in the bank (do not duplicate):")
        lines += [f"- {t}" for t in avoid]
    return "\n".join(lines)


def generate(topic_name: str, topic_desc: str, subtopic: str, difficulty: str, count: int,
             instructions: str, avoid: list[str]) -> list[GeneratedMCQ]:
    if genai is None:
        raise HTTPException(503, "The google-genai package is not installed on the backend.")
    if not is_configured():
        raise HTTPException(503, "Gemini is not configured. Add GEMINI_API_KEY to backend/.env and restart the API.")

    client = genai.Client(
        api_key=settings.gemini_api_key.strip(),
        http_options=genai_types.HttpOptions(
            timeout=settings.gemini_timeout_seconds * 1000,
            # One retry for transient errors (e.g. 503 "overloaded"); quota errors still surface quickly.
            retry_options=genai_types.HttpRetryOptions(attempts=2),
        ),
    )
    try:
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=_prompt(topic_name, topic_desc, subtopic, difficulty, count, instructions, avoid),
            config=genai_types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=list[GeneratedMCQ],
                temperature=0.9,
            ),
        )
    except genai_errors.APIError as exc:
        raise _map_api_error(exc) from exc
    except (httpx.TimeoutException, TimeoutError) as exc:
        raise HTTPException(504, "Gemini did not respond in time. Try a smaller batch.") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Could not reach the Gemini API. Check the internet connection.") from exc

    parsed = response.parsed
    if not isinstance(parsed, list):
        reason = ""
        if response.candidates and response.candidates[0].finish_reason:
            reason = f" (finish reason: {response.candidates[0].finish_reason})"
        raise HTTPException(502, f"Gemini returned no usable questions{reason}. Try again.")
    return parsed


def _map_api_error(exc: "genai_errors.APIError") -> HTTPException:
    message = (exc.message or "").strip()
    text = f"{exc.status or ''} {message}".lower()
    if "api key" in text or "api_key" in text or exc.code in (401, 403):
        return HTTPException(502, "Gemini rejected the API key. Check GEMINI_API_KEY in backend/.env.")
    if exc.code == 429 or "resource_exhausted" in text or "quota" in text:
        return HTTPException(429, "Gemini quota or rate limit reached. Wait a minute and try again, or use a smaller batch.")
    if exc.code == 404:
        hint = f" Google says: {message[:200]}" if message else ""
        return HTTPException(502, f"Gemini model '{settings.gemini_model}' is not available. Check GEMINI_MODEL in backend/.env.{hint}")
    if exc.code and exc.code >= 500:
        return HTTPException(502, "Gemini is temporarily unavailable. Try again shortly.")
    return HTTPException(502, f"Gemini request failed: {message or exc.status or exc.code}")
