"""Examinations (Phase 5): the configuration a paper is generated for."""

from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.organisation import Centre, utcnow

# Which centres sit this examination. Each one gets its own paper variant.
exam_centres = Table(
    "exam_centres",
    Base.metadata,
    Column("exam_id", ForeignKey("exams.id", ondelete="CASCADE"), primary_key=True),
    Column("centre_id", ForeignKey("centres.id"), primary_key=True),
)


class Exam(Base):
    __tablename__ = "exams"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)  # Exam ID, e.g. EX-2026-001
    name: Mapped[str] = mapped_column(String(200))
    exam_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_minutes: Mapped[int] = mapped_column(Integer)
    instructions: Mapped[str] = mapped_column(Text, default="")
    # The order of the ten topic sections in the paper (all ten topics, 9 questions each).
    topic_order: Mapped[list[int]] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(String(160), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    centres: Mapped[list[Centre]] = relationship(secondary=exam_centres, order_by=Centre.code)
    paper: Mapped["Paper | None"] = relationship(back_populates="exam", uselist=False)  # noqa: F821
