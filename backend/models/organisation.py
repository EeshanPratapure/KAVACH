"""People and places: exam centres, topics, question setters and trustees."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Centre(Base):
    __tablename__ = "centres"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)  # e.g. KV-DEL-001
    name: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(80))
    state: Mapped[str] = mapped_column(String(80))
    region: Mapped[str] = mapped_column(String(20))  # North / South / East / West / Central / North-East
    mode: Mapped[str] = mapped_column(String(10), index=True)  # "online" | "offline"
    capacity: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="active")
    # Phase 6: public-key fingerprint of the device bound to this centre.
    device_fingerprint: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)  # e.g. QA
    name: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[str] = mapped_column(String(255), default="")

    questions: Mapped[list["Question"]] = relationship(back_populates="topic")  # noqa: F821


class Setter(Base):
    __tablename__ = "setters"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(12), unique=True)  # e.g. S-01
    name: Mapped[str] = mapped_column(String(120))
    institution: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(160))
    quota: Mapped[int] = mapped_column(Integer, default=75)
    primary_topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    questions: Mapped[list["Question"]] = relationship(back_populates="setter")  # noqa: F821


class Trustee(Base):
    __tablename__ = "trustees"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(12), unique=True)  # e.g. T-1
    name: Mapped[str] = mapped_column(String(120))
    designation: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(160))
    # Placeholder only; real WhatsApp numbers come from backend/.env (TWILIO_TRUSTEE_NUMBERS).
    phone: Mapped[str] = mapped_column(String(32), default="")
    # Unused: trustees sign in through their user account (Phase 4). Kept for schema compatibility.
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Phase 6: Ed25519 public key (hex) that verifies this trustee's signed decisions. The private
    # key stays on the backend in backend/keys/trustees/ (git-ignored).
    public_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
