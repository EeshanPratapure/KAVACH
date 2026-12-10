"""Examination papers (Phase 5), centre variants with their Paper DNA, and trustee approvals (Phase 6).

Paper status: draft (editable) -> finalised (content locked, SHA-256 fixed, centre variants created)
-> pending_approval / approved / distributed / revoked in later phases.
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.organisation import Centre, utcnow


class Paper(Base):
    __tablename__ = "papers"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(24), unique=True)  # master Paper ID, e.g. KVP-2026-001
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    # SHA-256 over the canonical paper content; set when finalised. Trustees approve this exact hash.
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    exam_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    exam_id: Mapped[int | None] = mapped_column(ForeignKey("exams.id"), unique=True, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)  # +1 on every regeneration
    generated_by: Mapped[str] = mapped_column(String(160), default="")
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finalised_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    exam: Mapped["Exam | None"] = relationship(back_populates="paper")  # noqa: F821
    items: Mapped[list["PaperQuestion"]] = relationship(
        back_populates="paper", cascade="all, delete-orphan", order_by="PaperQuestion.position"
    )
    variants: Mapped[list["PaperVariant"]] = relationship(
        back_populates="paper", cascade="all, delete-orphan", order_by="PaperVariant.code"
    )
    approvals: Mapped[list["Approval"]] = relationship(
        back_populates="paper", cascade="all, delete-orphan"
    )


class PaperQuestion(Base):
    """One of the 90 questions in the master paper. `snapshot` freezes the question exactly as it
    was selected (text, options, correct answer, explanation), so later edits in the question bank
    never change a generated paper."""

    __tablename__ = "paper_questions"
    __table_args__ = (UniqueConstraint("paper_id", "question_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"))
    position: Mapped[int] = mapped_column(Integer)  # 1..90 in the master paper
    topic_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    setter_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    difficulty: Mapped[str] = mapped_column(String(10), default="")
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    paper: Mapped[Paper] = relationship(back_populates="items")


class PaperVariant(Base):
    """A centre-specific version of a finalised paper: same 90 questions, its own question and
    option order. Holds only public identifiers; the order itself lives encrypted in PaperDNA."""

    __tablename__ = "paper_variants"
    __table_args__ = (UniqueConstraint("paper_id", "centre_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id", ondelete="CASCADE"), index=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"), index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)  # variant Paper ID
    # SHA-256 of the mapping; identifies the variant without revealing it.
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    paper: Mapped[Paper] = relationship(back_populates="variants")
    centre: Mapped[Centre] = relationship()
    dna: Mapped["PaperDNA"] = relationship(
        back_populates="variant", cascade="all, delete-orphan", uselist=False
    )


class PaperDNA(Base):
    """The original-to-variant mapping of one variant, encrypted with AES-256-GCM.
    Kept for leak investigation (Phase 8); never returned by any API."""

    __tablename__ = "paper_dna"

    id: Mapped[int] = mapped_column(primary_key=True)
    variant_id: Mapped[int] = mapped_column(
        ForeignKey("paper_variants.id", ondelete="CASCADE"), unique=True, index=True
    )
    algorithm: Mapped[str] = mapped_column(String(20), default="AES-256-GCM")
    key_id: Mapped[str] = mapped_column(String(16))  # first 16 hex chars of SHA-256(key)
    nonce: Mapped[bytes] = mapped_column(LargeBinary)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    variant: Mapped[PaperVariant] = relationship(back_populates="dna")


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
