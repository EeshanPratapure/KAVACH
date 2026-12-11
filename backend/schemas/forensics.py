"""Request/response models for the Paper DNA registry and leak investigations (Phase 9).

No model here carries a variant's question/option order (the Paper DNA), an answer key or a key.
Analysis results include, for the evidence questions only, the positions held by the top-ranked
candidates — the matching evidence an authorised investigator needs.
"""

from typing import Any, Literal

from pydantic import BaseModel, Field

from schemas.system import UtcDatetime

InvestigationStatus = Literal["open", "in_review", "escalated", "closed"]


# ---------- registry ----------

class RegistryRecordOut(BaseModel):
    id: int
    paper_code: str
    paper_version: int
    paper_sha256: str
    exam_id: int | None
    exam_code: str
    exam_name: str
    exam_date: UtcDatetime | None
    questions: int
    status: str
    variants: int
    active_variants: int
    registered_at: UtcDatetime
    discarded_at: UtcDatetime | None


class RegistryEntryOut(BaseModel):
    id: int
    record_id: int
    paper_code: str
    paper_version: int
    exam_code: str
    variant_code: str
    centre_code: str
    centre_name: str
    centre_city: str
    centre_mode: str
    fingerprint: str
    status: str
    registered_at: UtcDatetime
    discarded_at: UtcDatetime | None


class RegistryEntryPage(BaseModel):
    items: list[RegistryEntryOut]
    total: int
    page: int
    page_size: int


class RegistryCheck(BaseModel):
    name: str
    ok: bool
    detail: str


class RegistryFailure(BaseModel):
    variant: str
    centre: str
    problems: list[str]


class RegistryVerifyOut(BaseModel):
    record_id: int
    paper_code: str
    ok: bool
    checks: list[RegistryCheck]
    variants_checked: int
    failures: list[RegistryFailure]


# ---------- investigations ----------

class InvestigationIn(BaseModel):
    title: str = Field(min_length=5, max_length=200)
    description: str = Field(default="", max_length=4000)
    exam_id: int | None = None


class InvestigationPatch(BaseModel):
    status: InvestigationStatus
    reason: str = Field(default="", max_length=1000)


class NoteIn(BaseModel):
    text: str = Field(min_length=2, max_length=4000)


class ReviewTextIn(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)


class AnalyseIn(BaseModel):
    source: Literal["ocr", "reviewed"] = "ocr"


class AnalysisSummary(BaseModel):
    id: int
    run_no: int
    text_source: str
    outcome: str
    top_label: str
    created_by: str
    created_at: UtcDatetime


class AnalysisOut(AnalysisSummary):
    text_sha256: str
    result: dict[str, Any]


class EvidenceOut(BaseModel):
    id: int
    filename: str
    kind: str
    content_type: str
    size: int
    sha256: str
    pages: int
    ocr_method: str
    ocr_text: str
    ocr_warnings: list[str]
    reviewed_text: str | None
    reviewed_by: str | None
    reviewed_at: UtcDatetime | None
    uploaded_by: str
    uploaded_at: UtcDatetime
    analyses: list[AnalysisSummary]
    latest: AnalysisOut | None


class EntryOut(BaseModel):
    id: int
    kind: str
    actor: str
    at: UtcDatetime
    text: str
    details: dict[str, Any]


class ExamRef(BaseModel):
    id: int
    code: str
    name: str


class InvestigationSummary(BaseModel):
    id: int
    code: str
    title: str
    status: str
    exam: ExamRef | None
    evidence: int
    latest_outcome: str | None
    latest_lead: str
    created_by: str
    created_at: UtcDatetime
    updated_at: UtcDatetime


class InvestigationOut(InvestigationSummary):
    description: str
    closed_at: UtcDatetime | None
    evidence_files: list[EvidenceOut]
    history: list[EntryOut]


class ForensicsOverview(BaseModel):
    investigations: list[InvestigationSummary]
    counts: dict[str, int]
    registry: list[RegistryRecordOut]
    exams: list[ExamRef]
    limits: dict[str, Any]
