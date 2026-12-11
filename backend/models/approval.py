"""Trustee approval (Phase 6): approval rounds, signed trustee decisions, one-time review
challenges and the notification delivery log.

A round binds one submission of a finalised paper to the SHA-256 of its canonical examination
package. Each trustee decides at most once per round (database unique constraint). A paper is
released (status "approved") only when at least 3 distinct trustees' Ed25519-signed approvals
verify against the round's package hash. Any change to the paper voids the round; a new round
is needed.
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.organisation import Trustee, utcnow

ROUND_STATUSES = ("open", "approved", "rejected", "withdrawn", "invalidated")


class ApprovalRound(Base):
    __tablename__ = "approval_rounds"
    __table_args__ = (UniqueConstraint("paper_id", "round_no"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)  # e.g. KVP-2027-001-R1
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id", ondelete="CASCADE"), index=True)
    round_no: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    required: Mapped[int] = mapped_column(Integer, default=3)
    # SHA-256 of the master paper and of the whole package (paper hash + exam + centre variants).
    paper_sha256: Mapped[str] = mapped_column(String(64))
    package_sha256: Mapped[str] = mapped_column(String(64))
    # The canonical package manifest that was hashed (no answers, no Paper DNA mapping).
    manifest: Mapped[dict] = mapped_column(JSON)
    submitted_by: Mapped[str] = mapped_column(String(160))
    submitted_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_reason: Mapped[str] = mapped_column(Text, default="")

    paper: Mapped["Paper"] = relationship(back_populates="rounds")  # noqa: F821
    decisions: Mapped[list["TrusteeDecision"]] = relationship(
        back_populates="round", cascade="all, delete-orphan", order_by="TrusteeDecision.decided_at"
    )


class TrusteeDecision(Base):
    """One trustee's signed decision in one round. `payload` is the exact canonical text that was
    signed; verification rebuilds it from the row, so editing any field breaks the signature."""

    __tablename__ = "trustee_decisions"
    __table_args__ = (UniqueConstraint("round_id", "trustee_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    round_id: Mapped[int] = mapped_column(ForeignKey("approval_rounds.id", ondelete="CASCADE"), index=True)
    trustee_id: Mapped[int] = mapped_column(ForeignKey("trustees.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    decision: Mapped[str] = mapped_column(String(10))  # approve | reject
    comment: Mapped[str] = mapped_column(Text, default="")
    package_sha256: Mapped[str] = mapped_column(String(64))
    nonce: Mapped[str] = mapped_column(String(64), unique=True)  # consumed review challenge
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    algorithm: Mapped[str] = mapped_column(String(16), default="Ed25519")
    key_id: Mapped[str] = mapped_column(String(16))
    payload: Mapped[str] = mapped_column(Text)
    signature: Mapped[str] = mapped_column(String(128))  # hex

    round: Mapped[ApprovalRound] = relationship(back_populates="decisions")
    trustee: Mapped[Trustee] = relationship()


class ReviewChallenge(Base):
    """A single-use token issued when a trustee opens a paper for review. A decision must present
    it; it is bound to that user and round, expires, and is consumed — so a captured or repeated
    request can't be replayed. Only its SHA-256 is stored."""

    __tablename__ = "review_challenges"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    round_id: Mapped[int] = mapped_column(ForeignKey("approval_rounds.id", ondelete="CASCADE"), index=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Notification(Base):
    """Delivery log for WhatsApp notices (Twilio sandbox) and their simulated fallback.
    Messages only point people to the portal; nothing can be approved by message."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    event: Mapped[str] = mapped_column(String(40), index=True)  # round_opened, decision, round_closed
    channel: Mapped[str] = mapped_column(String(16), default="whatsapp")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    recipient: Mapped[str] = mapped_column(String(160))  # e.g. "T-1 Dr. Meenakshi Raghavan"
    to_masked: Mapped[str] = mapped_column(String(40), default="")  # e.g. whatsapp:+91******3210
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text)
    href: Mapped[str] = mapped_column(String(200), default="")
    # queued -> sent | failed ; or simulated (Twilio not configured / no number for this person)
    status: Mapped[str] = mapped_column(String(12), default="queued", index=True)
    provider_sid: Mapped[str] = mapped_column(String(64), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    round_id: Mapped[int | None] = mapped_column(ForeignKey("approval_rounds.id", ondelete="SET NULL"),
                                                 nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # TRUSTLINE (Phase 11). Statuses add: retrying, delivered, read (Twilio receipts), in_app (never sent
    # by WhatsApp) and replied (answer to an inbound command).
    category: Mapped[str] = mapped_column(String(16), default="")  # approval, question, distribution, security…
    provider: Mapped[str] = mapped_column(String(16), default="")  # twilio | mock
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dedupe_key: Mapped[str] = mapped_column(String(120), default="", index=True)
