"""KAVACH AIRLOCK (Phase 8): pre-authorised offline release for offline centres.

- VaultDevice: the centre's AIRLOCK vault (a browser on the centre's machine). Its Ed25519 key is
  created in the browser as a non-extractable Web Crypto key; only the public key is stored here.
  It signs the vault's local audit events and provisioning receipts.
- CustodianKey: one of the two custodians (slot A or B) of an offline centre. The P-256 public key
  comes from the custodian's browser; the private key never leaves that device and is stored there
  only encrypted under the custodian's passphrase.
- AuthorizationCapsule (TAC): the signed, centre-specific release authorisation. It carries the
  trustee approval evidence, the release policy and the package data key split into two halves,
  each encrypted to one custodian, so neither custodian alone can open the paper.
- AirlockEvent: the vault's signed, hash-chained local audit events, synchronised after reconnection.
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.organisation import Centre, utcnow


class VaultDevice(Base):
    __tablename__ = "vault_devices"
    __table_args__ = (
        Index("uq_vault_device_active", "centre_id", unique=True,
              sqlite_where=text("revoked_at IS NULL"), postgresql_where=text("revoked_at IS NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"), index=True)
    public_key: Mapped[str] = mapped_column(String(64))  # Ed25519, hex
    key_id: Mapped[str] = mapped_column(String(16), unique=True)
    registered_by_user_id: Mapped[int] = mapped_column(Integer)
    registered_by: Mapped[str] = mapped_column(String(160))
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Audit chain position confirmed by the server (last synchronised event).
    last_seq: Mapped[int] = mapped_column(Integer, default=0)
    last_hash: Mapped[str] = mapped_column(String(64), default="0" * 64)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    centre: Mapped[Centre] = relationship()


class CustodianKey(Base):
    __tablename__ = "custodian_keys"
    __table_args__ = (
        Index("uq_custodian_slot_active", "centre_id", "slot", unique=True,
              sqlite_where=text("revoked_at IS NULL"), postgresql_where=text("revoked_at IS NULL")),
        Index("uq_custodian_user_active", "centre_id", "user_id", unique=True,
              sqlite_where=text("revoked_at IS NULL"), postgresql_where=text("revoked_at IS NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    slot: Mapped[str] = mapped_column(String(1))  # "A" | "B"
    algorithm: Mapped[str] = mapped_column(String(20), default="ECDH-P256")
    public_key: Mapped[str] = mapped_column(String(130))  # uncompressed P-256 point, hex (65 bytes)
    key_id: Mapped[str] = mapped_column(String(16))
    device_key_id: Mapped[str] = mapped_column(String(16))  # the vault that holds the wrapped private key
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship()  # noqa: F821


class AuthorizationCapsule(Base):
    __tablename__ = "authorization_capsules"
    __table_args__ = (
        Index("uq_capsule_active", "package_id", unique=True,
              sqlite_where=text("status = 'active'"), postgresql_where=text("status = 'active'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, index=True)  # e.g. TAC-KVP-2027-001-V0042-1
    package_id: Mapped[int] = mapped_column(ForeignKey("centre_packages.id"), index=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"), index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id"), index=True)
    round_id: Mapped[int] = mapped_column(ForeignKey("approval_rounds.id"))
    status: Mapped[str] = mapped_column(String(12), index=True)  # active | revoked
    manifest: Mapped[dict] = mapped_column(JSON)
    signature: Mapped[str] = mapped_column(String(128))
    signing_key_id: Mapped[str] = mapped_column(String(16))
    not_before: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    not_after: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    issued_by: Mapped[str] = mapped_column(String(160))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by: Mapped[str] = mapped_column(String(160), default="")
    revoke_reason: Mapped[str] = mapped_column(Text, default="")
    revocation: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # signed notice body
    revocation_signature: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Reported by the vault's signed audit events after reconnection.
    provisioned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    released_by: Mapped[str] = mapped_column(String(320), default="")
    release_flag: Mapped[str] = mapped_column(String(200), default="")  # e.g. device time outside policy


class AirlockEvent(Base):
    __tablename__ = "airlock_events"
    __table_args__ = (UniqueConstraint("device_id", "seq", name="uq_airlock_event_seq"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("vault_devices.id"), index=True)
    centre_id: Mapped[int] = mapped_column(Integer, index=True)
    event_id: Mapped[str] = mapped_column(String(64), unique=True)  # UUID made by the vault
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(40))
    body: Mapped[str] = mapped_column(Text)  # the exact signed JSON text
    hash: Mapped[str] = mapped_column(String(64))
    prev_hash: Mapped[str] = mapped_column(String(64))
    signature: Mapped[str] = mapped_column(String(128))
    device_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    capsule_code: Mapped[str] = mapped_column(String(48), default="")
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    received_by: Mapped[str] = mapped_column(String(160), default="")
