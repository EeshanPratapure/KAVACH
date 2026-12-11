"""KAVACH TRUSTLINE (Phase 11): webhook events received from the WhatsApp provider.

One row per inbound message, delivery receipt, refused (bad signature) call, duplicate and portal
simulation. (kind, ref) is unique, so a provider retrying the same webhook is recognised and ignored.
Outbound messages themselves live in the `notifications` table (also the in-app inbox)."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database import Base
from models.organisation import utcnow


class TrustlineEvent(Base):
    __tablename__ = "trustline_events"
    __table_args__ = (UniqueConstraint("kind", "ref", name="uq_trustline_event"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)  # inbound | status | rejected | duplicate | simulated
    provider: Mapped[str] = mapped_column(String(16), default="")
    ref: Mapped[str] = mapped_column(String(80))  # MessageSid, "MessageSid:status", or a random id
    from_masked: Mapped[str] = mapped_column(String(40), default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    command: Mapped[str] = mapped_column(String(40), default="")
    outcome: Mapped[str] = mapped_column(String(24), default="")
    detail: Mapped[str] = mapped_column(String(300), default="")
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
