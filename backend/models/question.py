"""Question bank."""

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
    options: Mapped[list[str]] = mapped_column(JSON)  # four answer choices
    correct_index: Mapped[int] = mapped_column(Integer)  # 0..3
    difficulty: Mapped[str] = mapped_column(String(10), index=True)  # easy | medium | hard
    status: Mapped[str] = mapped_column(String(12), index=True, default="pending")
    source: Mapped[str] = mapped_column(String(12), default="manual")  # manual | pdf | image | seed
    # SHA-256 of normalised text — used for exact-duplicate detection (Phase 3).
    content_hash: Mapped[str] = mapped_column(String(64), index=True)

    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id"), index=True)
    setter_id: Mapped[int] = mapped_column(ForeignKey("setters.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    topic: Mapped["Topic"] = relationship(back_populates="questions")  # noqa: F821
    setter: Mapped["Setter"] = relationship(back_populates="questions")  # noqa: F821
