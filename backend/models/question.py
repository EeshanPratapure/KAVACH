"""Question bank.

Status lifecycle: draft -> pending -> approved | rejected.
Only APPROVED questions are eligible for the paper generator (see services/question_bank.py).
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.organisation import utcnow


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)  # e.g. QA-0001
    text: Mapped[str] = mapped_column(Text)
    subtopic: Mapped[str] = mapped_column(String(120), default="")
    options: Mapped[list[str]] = mapped_column(JSON)  # four answer choices
    correct_index: Mapped[int] = mapped_column(Integer)  # 0..3
    explanation: Mapped[str] = mapped_column(Text, default="")
    difficulty: Mapped[str] = mapped_column(String(10), index=True)  # easy | medium | hard
    status: Mapped[str] = mapped_column(String(12), index=True, default="draft")
    source: Mapped[str] = mapped_column(String(12), default="manual")  # manual | ai | ocr | seed
    # e.g. the Gemini model name, or "scan.pdf · sha256 1a2b…" for OCR imports.
    source_detail: Mapped[str] = mapped_column(String(200), default="")
    # SHA-256 of normalised text — used for exact-duplicate detection.
    content_hash: Mapped[str] = mapped_column(String(64), index=True)

    # Duplicate review: none | suspected | cleared. Suspected questions cannot be approved
    # until a reviewer clears the flag (or rejects the question). Nothing is deleted automatically.
    duplicate_status: Mapped[str] = mapped_column(String(12), default="none", index=True)
    duplicate_kind: Mapped[str | None] = mapped_column(String(10), nullable=True)  # exact | similar
    duplicate_of_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duplicate_score: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 0..100

    review_note: Mapped[str] = mapped_column(Text, default="")

    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id"), index=True)
    setter_id: Mapped[int] = mapped_column(ForeignKey("setters.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    topic: Mapped["Topic"] = relationship(back_populates="questions")  # noqa: F821
    setter: Mapped["Setter"] = relationship(back_populates="questions")  # noqa: F821
