"""Append-only, hash-chained audit logging.

entry_hash = SHA-256(prev_hash + canonical JSON of the entry). Changing any stored
row afterwards makes `verify_chain` report the first broken link. This makes tampering
*detectable*; it does not by itself prevent someone with database access from rewriting
the whole chain.
"""

from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from models import AuditLog
from utils.hashing import GENESIS_HASH, canonical_json, sha256_hex

# Phase 12: two concurrent requests could read the same "last" entry and fork the chain. Each append
# therefore takes a write lock BEFORE reading the last entry, held until the transaction ends:
# PostgreSQL - a transaction-level advisory lock (works across workers and instances);
# SQLite - a no-op UPDATE, which makes the driver begin the transaction and take SQLite's write lock.
_AUDIT_LOCK_KEY = 0x4B415641  # "KAVA"


def _lock_chain(db: Session) -> None:
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _AUDIT_LOCK_KEY})
    elif dialect == "sqlite":
        db.execute(text("UPDATE audit_logs SET id = id WHERE 0"))


def _entry_payload(entry: AuditLog) -> str:
    ts = entry.timestamp
    if ts.tzinfo is None:  # SQLite returns naive datetimes; they were stored as UTC
        ts = ts.replace(tzinfo=timezone.utc)
    return canonical_json(
        {
            "timestamp": ts.isoformat(),
            "category": entry.category,
            "action": entry.action,
            "actor": entry.actor,
            "target": entry.target,
            "severity": entry.severity,
            "details": entry.details,
        }
    )


def compute_hash(prev_hash: str, entry: AuditLog) -> str:
    return sha256_hex(prev_hash + _entry_payload(entry))


def log_event(
    db: Session,
    *,
    category: str,
    action: str,
    actor: str,
    target: str = "",
    severity: str = "info",
    details: dict | None = None,
    timestamp: datetime | None = None,
    commit: bool = True,
) -> AuditLog:
    _lock_chain(db)
    last = db.scalar(select(AuditLog).order_by(AuditLog.id.desc()).limit(1))
    prev_hash = last.entry_hash if last else GENESIS_HASH
    entry = AuditLog(
        timestamp=(timestamp or datetime.now(timezone.utc)).replace(microsecond=0),
        category=category,
        action=action,
        actor=actor,
        target=target,
        severity=severity,
        details=details or {},
        prev_hash=prev_hash,
    )
    entry.entry_hash = compute_hash(prev_hash, entry)
    db.add(entry)
    db.flush()
    # TRUSTLINE (Phase 11): role-based WhatsApp/in-app notices for this action, in the same transaction.
    from services.trustline_rules import on_audit_event  # local import: avoids an import cycle

    on_audit_event(db, entry)
    if commit:
        db.commit()
    return entry


def verify_chain(db: Session) -> dict:
    """Walk the chain from the first entry and report whether it is intact."""
    prev = GENESIS_HASH
    count = 0
    for entry in db.scalars(select(AuditLog).order_by(AuditLog.id)):
        if entry.prev_hash != prev or compute_hash(prev, entry) != entry.entry_hash:
            return {"intact": False, "checked": count, "broken_at_id": entry.id}
        prev = entry.entry_hash
        count += 1
    return {"intact": True, "checked": count, "broken_at_id": None}
