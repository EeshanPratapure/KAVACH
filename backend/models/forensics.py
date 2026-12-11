"""Paper DNA registry and leak investigations (Phase 9).

Registry (append-only; rows are never deleted, only marked "discarded" when a paper is reopened):
- DnaPaperRecord: one finalised version of a master paper. Its question content (text and options,
  in master order; no answers or explanations) is stored only AES-256-GCM encrypted.
- DnaRegistryEntry: one centre variant of that version — exam, paper, centre, its public fingerprint and
  a copy of its encrypted question/option order (the Paper DNA). No API returns the order.

Investigations (Audit Officer only):
- Investigation: a case; optional exam scope; status open -> in_review -> escalated -> closed.
- EvidenceFile: an uploaded suspected leaked copy. The original is stored encrypted on disk with its
  SHA-256; the OCR text is kept unchanged and an investigator may add a corrected ("reviewed") text.
- ForensicAnalysis: one matching run against the registry (inputs, ranked candidates, verdict).
- InvestigationEntry: the case history (uploads, analyses, notes, status changes, views, exports).
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.organisation import utcnow


class DnaPaperRecord(Base):
    __tablename__ = "dna_paper_records"
    __table_args__ = (UniqueConstraint("paper_code", "paper_sha256"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)  # live row, if it still exists
    paper_code: Mapped[str] = mapped_column(String(24), index=True)
    paper_version: Mapped[int] = mapped_column(Integer, default=1)
    paper_sha256: Mapped[str] = mapped_column(String(64))
    exam_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    exam_code: Mapped[str] = mapped_column(String(20))
    exam_name: Mapped[str] = mapped_column(String(200))
    exam_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    questions: Mapped[int] = mapped_column(Integer, default=90)
    sections: Mapped[list] = mapped_column(JSON)  # master positions per topic section, in paper order
    content_sha256: Mapped[str] = mapped_column(String(64))  # of the canonical (unencrypted) content
    key_id: Mapped[str] = mapped_column(String(16))
    nonce: Mapped[bytes] = mapped_column(LargeBinary)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(String(12), default="active")  # active | discarded
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    entries: Mapped[list["DnaRegistryEntry"]] = relationship(back_populates="record", order_by="DnaRegistryEntry.id")


class DnaRegistryEntry(Base):
    __tablename__ = "dna_registry"

    id: Mapped[int] = mapped_column(primary_key=True)
    record_id: Mapped[int] = mapped_column(ForeignKey("dna_paper_records.id"), index=True)
    variant_code: Mapped[str] = mapped_column(String(32), index=True)
    centre_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    centre_code: Mapped[str] = mapped_column(String(20), index=True)
    centre_name: Mapped[str] = mapped_column(String(200), default="")
    centre_city: Mapped[str] = mapped_column(String(100), default="")
    centre_mode: Mapped[str] = mapped_column(String(10), default="")
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    key_id: Mapped[str] = mapped_column(String(16))
    nonce: Mapped[bytes] = mapped_column(LargeBinary)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)  # same AAD binding as PaperDNA
    status: Mapped[str] = mapped_column(String(12), default="active")
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    record: Mapped[DnaPaperRecord] = relationship(back_populates="entries")


class Investigation(Base):
    __tablename__ = "investigations"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(24), unique=True, index=True)  # INV-2026-0001
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    exam_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # optional scope
    status: Mapped[str] = mapped_column(String(12), default="open", index=True)
    created_by_user_id: Mapped[int] = mapped_column(Integer)
    created_by: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    evidence: Mapped[list["EvidenceFile"]] = relationship(back_populates="investigation", order_by="EvidenceFile.id")
    entries: Mapped[list["InvestigationEntry"]] = relationship(order_by="InvestigationEntry.id")


class EvidenceFile(Base):
    __tablename__ = "forensic_evidence"

    id: Mapped[int] = mapped_column(primary_key=True)
    investigation_id: Mapped[int] = mapped_column(ForeignKey("investigations.id"), index=True)
    filename: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(10))  # pdf | image
    content_type: Mapped[str] = mapped_column(String(40))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    stored_name: Mapped[str] = mapped_column(String(160))
    key_id: Mapped[str] = mapped_column(String(16))
    nonce: Mapped[bytes] = mapped_column(LargeBinary)
    pages: Mapped[int] = mapped_column(Integer, default=1)
    ocr_method: Mapped[str] = mapped_column(String(60), default="")
    ocr_text: Mapped[str] = mapped_column(Text, default="")
    ocr_warnings: Mapped[list] = mapped_column(JSON, default=list)
    reviewed_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(160), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    uploaded_by_user_id: Mapped[int] = mapped_column(Integer)
    uploaded_by: Mapped[str] = mapped_column(String(160))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    investigation: Mapped[Investigation] = relationship(back_populates="evidence")
    analyses: Mapped[list["ForensicAnalysis"]] = relationship(order_by="ForensicAnalysis.id")


class ForensicAnalysis(Base):
    __tablename__ = "forensic_analyses"

    id: Mapped[int] = mapped_column(primary_key=True)
    evidence_id: Mapped[int] = mapped_column(ForeignKey("forensic_evidence.id"), index=True)
    run_no: Mapped[int] = mapped_column(Integer)
    text_source: Mapped[str] = mapped_column(String(10))  # ocr | reviewed
    text_sha256: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(14))  # strong | moderate | inconclusive | insufficient
    record_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    top_entry_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    top_label: Mapped[str] = mapped_column(String(80), default="")
    result: Mapped[dict] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class InvestigationEntry(Base):
    __tablename__ = "investigation_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    investigation_id: Mapped[int] = mapped_column(ForeignKey("investigations.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # created|evidence|analysis|review|note|status|viewed|exported|file
    actor: Mapped[str] = mapped_column(String(160))
    actor_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    text: Mapped[str] = mapped_column(Text, default="")
    details: Mapped[dict] = mapped_column(JSON, default=dict)
