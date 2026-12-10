"""Request/response models for KAVACH AIRLOCK (Phase 8).

Nothing here carries a private key, a passphrase, a package data key or an answer key. Capsules carry
only the data key's two halves, each encrypted to one custodian's public key.
"""

from typing import Literal

from pydantic import BaseModel, Field

from schemas.system import UtcDatetime


class SignedTime(BaseModel):
    time_json: str
    signature: str


class TrusteeAnchor(BaseModel):
    code: str
    name: str
    public_key: str
    key_id: str


class TrustBundle(BaseModel):
    """What the vault pins when it is registered: the key that signs capsules and the trustee keys."""
    distribution_public_key: str
    signing_key_id: str
    trustees: list[TrusteeAnchor]
    # The same trustee list, signed by the distribution key: the vault only accepts trustee keys from this.
    trustees_json: str
    trustees_signature: str
    time: SignedTime


class DeviceIn(BaseModel):
    public_key: str = Field(pattern=r"^[0-9a-f]{64}$")


class DeviceOut(BaseModel):
    key_id: str
    public_key: str
    registered_by: str
    registered_at: UtcDatetime
    last_seq: int
    last_hash: str
    last_sync_at: UtcDatetime | None = None


class CustodianIn(BaseModel):
    public_key: str = Field(pattern=r"^04[0-9a-f]{128}$")
    device_key_id: str = Field(pattern=r"^[0-9a-f]{16}$")


class CustodianOut(BaseModel):
    slot: Literal["A", "B"]
    username: str
    name: str
    key_id: str
    public_key: str
    device_key_id: str
    created_at: UtcDatetime


class CapsuleDoc(BaseModel):
    capsule_id: int
    code: str
    manifest_json: str
    signature: str
    signing_key_id: str


class RevocationDoc(BaseModel):
    notice_json: str
    signature: str


class CentrePackageRef(BaseModel):
    id: int
    code: str
    exam_code: str
    exam_name: str
    status: str
    size_bytes: int
    ciphertext_sha256: str


class CapsuleSummary(BaseModel):
    id: int
    code: str
    status: str
    exam_code: str
    package_code: str
    round_code: str
    not_before: UtcDatetime
    not_after: UtcDatetime
    issued_by: str
    issued_at: UtcDatetime
    revoked_at: UtcDatetime | None = None
    revoked_by: str = ""
    revoke_reason: str = ""
    provisioned_at: UtcDatetime | None = None
    released_at: UtcDatetime | None = None
    released_by: str = ""
    release_flag: str = ""


class AirlockState(BaseModel):
    """The operator's view, fetched while online and cached by the vault for offline use."""
    centre_id: int
    centre_code: str
    centre_name: str
    centre_city: str
    me: str
    my_slot: str | None = None
    device: DeviceOut | None = None
    custodians: list[CustodianOut]
    package: CentrePackageRef | None = None
    capsule: CapsuleDoc | None = None
    capsule_summary: CapsuleSummary | None = None
    revocations: list[RevocationDoc]
    trust: TrustBundle


class SyncEvent(BaseModel):
    body: str = Field(max_length=20000)
    signature: str = Field(pattern=r"^[0-9a-f]{128}$")


class SyncIn(BaseModel):
    device_key_id: str = Field(pattern=r"^[0-9a-f]{16}$")
    events: list[SyncEvent] = Field(max_length=500)


class SyncRejected(BaseModel):
    id: str
    reason: str


class SyncResult(BaseModel):
    accepted: list[str]
    duplicates: list[str]
    rejected: list[SyncRejected]
    server_seq: int
    server_hash: str
    revocations: list[RevocationDoc]
    time: SignedTime


class AirlockEventOut(BaseModel):
    event_id: str
    seq: int
    kind: str
    hash: str
    device_time: UtcDatetime | None = None
    received_at: UtcDatetime
    received_by: str
    capsule_code: str
    data: dict


# ---------- controller ----------

class AirlockCentreRow(BaseModel):
    centre_id: int
    centre_code: str
    centre_name: str
    city: str
    operators: int
    device_key_id: str | None = None
    custodians: list[str]  # e.g. ["A · op.kv-x", "B · op2.kv-x"]
    package_id: int | None = None
    package_code: str | None = None
    package_status: str | None = None
    capsule: CapsuleSummary | None = None
    last_sync_at: UtcDatetime | None = None
    synced_events: int
    readiness: Literal["no_package", "needs_device", "needs_custodians", "ready_to_issue", "issued",
                       "provisioned", "released", "revoked", "flagged"]


class AirlockCounts(BaseModel):
    centres: int
    with_package: int
    devices: int
    custodians_complete: int
    capsules_active: int
    provisioned: int
    released: int
    revoked: int
    flagged: int


class AirlockExam(BaseModel):
    id: int
    code: str
    name: str
    exam_date: UtcDatetime
    released: bool


class AirlockOverview(BaseModel):
    exam: AirlockExam | None = None
    exams: list[AirlockExam]
    counts: AirlockCounts
    centres: list[AirlockCentreRow]
    not_before: UtcDatetime | None = None
    not_after: UtcDatetime | None = None


class IssueIn(BaseModel):
    centre_ids: list[int] | None = None


class IssueSkip(BaseModel):
    centre_code: str
    reason: str


class IssueResult(BaseModel):
    issued: list[CapsuleSummary]
    skipped: list[IssueSkip]


class RevokeIn(BaseModel):
    reason: str = Field(min_length=5, max_length=300)
