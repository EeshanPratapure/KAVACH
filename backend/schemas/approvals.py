"""Request/response models for trustee approval and notifications (Phase 6).

No model carries a private key, a review token's hash or a Paper DNA mapping.
"""

from typing import Literal

from pydantic import BaseModel, Field

from schemas.papers import CentreBrief, PaperItem
from schemas.system import UtcDatetime


class TrusteeBrief(BaseModel):
    code: str
    name: str
    designation: str


class DecisionOut(BaseModel):
    trustee: TrusteeBrief
    decision: Literal["approve", "reject"]
    comment: str
    decided_at: UtcDatetime
    package_sha256: str
    key_id: str
    signature: str
    signature_valid: bool
    problems: list[str]


class RoundOut(BaseModel):
    id: int
    code: str
    round_no: int
    status: str
    required: int
    total_trustees: int
    exam_id: int
    exam_code: str
    exam_name: str
    exam_date: UtcDatetime
    paper_code: str
    paper_status: str
    paper_sha256: str
    package_sha256: str
    centres: int
    online: int
    offline: int
    submitted_by: str
    submitted_at: UtcDatetime
    closed_at: UtcDatetime | None
    closed_reason: str
    # Hidden from trustees while the round is open (independent review): None means "not shown".
    approvals: int | None
    rejections: int | None
    decisions: list[DecisionOut] | None
    my_decision: Literal["approve", "reject"] | None = None
    can_decide: bool = False


class ApprovalStatus(BaseModel):
    """Controller view of one exam's paper: current round, every past round, release gate."""

    paper_status: str
    current: RoundOut | None
    rounds: list[RoundOut]
    can_submit: bool
    eligible_for_distribution: bool


class DecisionCheck(BaseModel):
    decision_id: int
    trustee: str
    decision: str
    signature_valid: bool
    hash_matches: bool
    valid: bool
    problems: list[str]


class VerifyReport(BaseModel):
    round: str
    package_sha256: str
    current_package_sha256: str
    package_ok: bool
    paper_ok: bool
    decisions: list[DecisionCheck]
    valid_approvals: int
    required: int
    all_signatures_valid: bool


class ManifestVariant(BaseModel):
    code: str
    centre: CentreBrief


class ReviewPackage(BaseModel):
    """What a trustee inspects, plus the one-time token their decision must quote."""

    round: RoundOut
    instructions: str
    duration_minutes: int
    topic_names: list[str]
    items: list[PaperItem]
    variants: list[ManifestVariant]
    review_token: str
    token_expires_at: UtcDatetime


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject"]
    comment: str = Field(default="", max_length=2000)
    package_sha256: str = Field(min_length=64, max_length=64)
    review_token: str = Field(min_length=20, max_length=200)


class DecisionResult(BaseModel):
    round: RoundOut
    outcome: Literal["recorded", "approved", "rejected"]
    message: str


class WithdrawIn(BaseModel):
    reason: str = Field(default="", max_length=500)


class PublicKeyOut(BaseModel):
    trustee: TrusteeBrief
    algorithm: str
    public_key: str | None
    key_id: str | None


class NotificationOut(BaseModel):
    id: int
    event: str
    recipient: str
    to_masked: str
    title: str
    body: str
    href: str
    status: str
    error: str
    created_at: UtcDatetime
    sent_at: UtcDatetime | None
    read: bool


class NotificationStatus(BaseModel):
    mode: Literal["twilio", "simulated"]
    configured_recipients: int
    detail: str
