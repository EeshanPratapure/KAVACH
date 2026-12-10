"""Examination papers, their questions and trustee approvals (filled in Phases 4–5)."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.organisation import utcnow


class Paper(Base):
    __tablename__ = "papers"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(24), unique=True)  # e.g. KVP-2026-001
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    # SHA-256 over the canonical paper content; trustees approve this exact hash.
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    exam_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    items: Mapped[list["PaperQuestion"]] = relationship(
        back_populates="paper", cascade="all, delete-orphan", order_by="PaperQuestion.position"
    )
    approvals: Mapped[list["Approval"]] = relationship(
        back_populates="paper", cascade="all, delete-orphan"
    )


class PaperQuestion(Base):
    __tablename__ = "paper_questions"
    __table_args__ = (UniqueConstraint("paper_id", "question_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"))
    position: Mapped[int] = mapped_column(Integer)  # 1..90

    paper: Mapped[Paper] = relationship(back_populates="items")


class Approval(Base):
    __tablename__ = "approvals"
    # One decision per trustee per paper — enforces "distinct" trustees at the DB level.
    __table_args__ = (UniqueConstraint("paper_id", "trustee_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id", ondelete="CASCADE"), index=True)
    trustee_id: Mapped[int] = mapped_column(ForeignKey("trustees.id"))
    decision: Mapped[str] = mapped_column(String(10))  # approve | reject
    paper_hash: Mapped[str] = mapped_column(String(64))  # hash the trustee saw when deciding
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    paper: Mapped[Paper] = relationship(back_populates="approvals")
