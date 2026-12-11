"""Centre distribution (Phase 7): encrypted, signed paper packages for each examination centre.

A CentrePackage is one centre's sealed copy of an approved paper: its own Paper DNA variant,
encrypted with AES-256-GCM under a fresh data key, described by an Ed25519-signed manifest that
binds it to the exam, centre, paper, variant and approval round. The encrypted file lives in
backend/packages/ (git-ignored); the data key is stored only wrapped (encrypted) with the backend's
package master key and is NOT given to centres in this phase.

PackageEvent records every download attempt, verification result, refused access, transfer and
retry, with the user and time.
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, LargeBinary, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.organisation import Centre, utcnow

# Package lifecycle.
#   online:  published -> downloading -> downloaded -> verified   (or failed; retry builds a new attempt)
#   offline: awaiting_transfer -> transferred (recorded by the controller; centre-side opening is a later phase)
#   any:     superseded (replaced by a newer attempt)
ACTIVE = ("published", "downloading", "downloaded", "verified", "failed", "awaiting_transfer", "transferred")


class CentrePackage(Base):
    __tablename__ = "centre_packages"
    __table_args__ = (
        UniqueConstraint("paper_id", "centre_id", "attempt", name="uq_package_attempt"),
        # At most one live (not superseded) package per paper and centre.
        Index("uq_package_active", "paper_id", "centre_id", unique=True,
              sqlite_where=text("status != 'superseded'"), postgresql_where=text("status != 'superseded'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, index=True)  # e.g. PKG-KVP-2027-001-0042-A1
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id"), index=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"), index=True)
    round_id: Mapped[int] = mapped_column(ForeignKey("approval_rounds.id"))
    centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"), index=True)
    variant_id: Mapped[int] = mapped_column(ForeignKey("paper_variants.id"))
    mode: Mapped[str] = mapped_column(String(10))  # centre mode when built: online | offline
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), index=True)

    # The sealed file and what it must hash to.
    file_name: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(Integer)
    ciphertext_sha256: Mapped[str] = mapped_column(String(64))
    content_sha256: Mapped[str] = mapped_column(String(64))  # of the plaintext, checked after decryption
    package_sha256: Mapped[str] = mapped_column(String(64))  # the approval round's package hash

    # Signed manifest (canonical JSON) and its Ed25519 signature by the KAVACH distribution key.
    manifest: Mapped[dict] = mapped_column(JSON)
    signature: Mapped[str] = mapped_column(String(128))
    signing_key_id: Mapped[str] = mapped_column(String(16))

    # The per-package AES-256 data key, wrapped with the package master key (never sent to centres).
    wrapped_key: Mapped[bytes] = mapped_column(LargeBinary)
    wrap_nonce: Mapped[bytes] = mapped_column(LargeBinary)
    master_key_id: Mapped[str] = mapped_column(String(16))

    created_by: Mapped[str] = mapped_column(String(160), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    first_download_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    downloaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by: Mapped[str] = mapped_column(String(160), default="")
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_reason: Mapped[str] = mapped_column(Text, default="")
    transferred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    transfer_medium: Mapped[str] = mapped_column(String(60), default="")
    transfer_reference: Mapped[str] = mapped_column(String(160), default="")
    transferred_by: Mapped[str] = mapped_column(String(160), default="")
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    centre: Mapped[Centre] = relationship()
    variant: Mapped["PaperVariant"] = relationship()  # noqa: F821
    events: Mapped[list["PackageEvent"]] = relationship(
        back_populates="package", cascade="all, delete-orphan", order_by="PackageEvent.id")


class PackageEvent(Base):
    """One download attempt, verification, refusal, transfer or retry."""

    __tablename__ = "package_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("centre_packages.id", ondelete="CASCADE"), index=True)
    centre_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actor: Mapped[str] = mapped_column(String(160), default="")
    kind: Mapped[str] = mapped_column(String(20))  # built | download | verify | denied | transfer | retry
    outcome: Mapped[str] = mapped_column(String(20))  # ok | partial | failed | refused
    range_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    range_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bytes_served: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    package: Mapped[CentrePackage] = relationship(back_populates="events")
