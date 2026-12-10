"""Request/response models for centre distribution (Phase 7).

No model carries a data key, the package master key, a private key, an answer key or a Paper DNA
mapping. Package manifests only hold IDs, hashes and sizes.
"""

from typing import Literal

from pydantic import BaseModel, Field

from schemas.system import UtcDatetime


class PackageEventOut(BaseModel):
    id: int
    package_code: str
    centre_code: str
    actor: str
    kind: str
    outcome: str
    range_start: int | None = None
    range_end: int | None = None
    bytes_served: int | None = None
    detail: dict | None = None
    created_at: UtcDatetime


class PackageOut(BaseModel):
    id: int
    code: str
    attempt: int
    status: str
    mode: str
    exam_id: int
    exam_code: str
    exam_name: str
    exam_date: UtcDatetime
    paper_code: str
    variant_code: str
    round_code: str
    centre_code: str
    size_bytes: int
    ciphertext_sha256: str
    package_sha256: str
    signing_key_id: str
    created_at: UtcDatetime
    first_download_at: UtcDatetime | None = None
    downloaded_at: UtcDatetime | None = None
    verified_at: UtcDatetime | None = None
    verified_by: str = ""
    failed_at: UtcDatetime | None = None
    failure_reason: str = ""
    transferred_at: UtcDatetime | None = None
    transfer_medium: str = ""
    transfer_reference: str = ""
    transferred_by: str = ""
    superseded_at: UtcDatetime | None = None


class CentreRow(BaseModel):
    id: int
    code: str
    name: str
    city: str
    state: str
    region: str
    mode: str
    assigned: bool
    operators: int
    package: PackageOut | None = None


class DistributionCounts(BaseModel):
    assigned: int
    online: int
    offline: int
    packaged: int
    pending: int
    downloaded: int
    verified: int
    failed: int
    awaiting_transfer: int
    transferred: int
    not_built: int


class DistributionExam(BaseModel):
    exam_id: int
    exam_code: str
    exam_name: str
    exam_date: UtcDatetime
    paper_code: str | None = None
    paper_status: str | None = None
    round_code: str | None = None
    eligible: bool
    counts: DistributionCounts


class DistributionOverview(DistributionExam):
    total_centres: int
    total_online: int
    total_offline: int
    signing_key_id: str
    centres: list[CentreRow]
    events: list[PackageEventOut]


class DistributeIn(BaseModel):
    # Omit (or null) for every centre assigned to the exam.
    centre_ids: list[int] | None = Field(default=None, max_length=1000)


class DistributeResult(BaseModel):
    created: int
    skipped: int
    online: int
    offline: int
    message: str


class RetryIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class TransferIn(BaseModel):
    medium: Literal["courier", "secure-usb", "hand-delivery", "other"]
    reference: str = Field(min_length=3, max_length=160)


class SignedManifest(BaseModel):
    package_id: int
    # The exact signed bytes (canonical JSON). Verify the signature over this string, then parse it.
    manifest_json: str
    signature: str
    algorithm: Literal["Ed25519"] = "Ed25519"
    public_key: str
    signing_key_id: str


class VerifyIn(BaseModel):
    ciphertext_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size: int = Field(ge=0)
    # What the browser concluded about the Ed25519 signature ("unsupported" if Web Crypto lacks Ed25519).
    client_signature: Literal["valid", "invalid", "unsupported"]


class CheckOut(BaseModel):
    name: str
    ok: bool
    detail: str


class VerifyResult(BaseModel):
    ok: bool
    status: str
    ready: bool
    checks: list[CheckOut]
    package: PackageOut


class CentrePackages(BaseModel):
    centre_code: str
    centre_mode: str
    ready: bool
    packages: list[PackageOut]
    events: list[PackageEventOut]


class DistributionKey(BaseModel):
    algorithm: Literal["Ed25519"] = "Ed25519"
    public_key: str
    key_id: str
