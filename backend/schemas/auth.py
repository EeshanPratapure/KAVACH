"""Request/response models for sign-in and role dashboards (Phase 4)."""

from pydantic import BaseModel, Field

from schemas.system import UtcDatetime


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=200)


class LinkedRecord(BaseModel):
    id: int
    code: str
    name: str
    detail: str = ""


class RoleInfo(BaseModel):
    code: str
    name: str
    description: str


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    email: str
    role: RoleInfo
    permissions: list[str]
    home: str
    setter: LinkedRecord | None = None
    trustee: LinkedRecord | None = None
    centre: LinkedRecord | None = None
    last_login_at: UtcDatetime | None = None


class SessionOut(BaseModel):
    user: UserOut
    expires_at: UtcDatetime


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=10, max_length=200)


class AdminUserOut(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    role_name: str
    linked: str
    is_active: bool
    last_login_at: UtcDatetime | None = None
    active_sessions: int


class PermissionOut(BaseModel):
    code: str
    description: str


class RoleMatrixRow(BaseModel):
    code: str
    name: str
    description: str
    users: int
    permissions: list[str]


class AccessOverview(BaseModel):
    users: list[AdminUserOut]
    roles: list[RoleMatrixRow]
    permissions: list[PermissionOut]
    failed_logins_24h: int


class AuditEventOut(BaseModel):
    id: int
    timestamp: UtcDatetime
    category: str
    action: str
    actor: str
    target: str
    severity: str
    entry_hash: str


class AuditOverview(BaseModel):
    chain_intact: bool
    checked: int
    broken_at_id: int | None
    total: int
    by_category: dict[str, int]
    last_24h: int
    warnings_24h: int
    failed_logins_24h: int
    recent: list[AuditEventOut]
    security: list[AuditEventOut]


class TrusteeSummary(BaseModel):
    code: str
    name: str
    designation: str
    has_account: bool
    last_login_at: UtcDatetime | None = None


class TrusteeOverview(BaseModel):
    me: TrusteeSummary
    trustees: list[TrusteeSummary]
    required_approvals: int
    papers_awaiting: int


class CentreOverview(BaseModel):
    code: str
    name: str
    city: str
    state: str
    region: str
    mode: str
    capacity: int
    status: str
    device_bound: bool
    operators: int


class RejectedItem(BaseModel):
    id: int
    code: str
    text: str
    note: str
    reviewed_at: UtcDatetime | None = None


class CountByKey(BaseModel):
    key: str
    label: str
    count: int


class SetterOverview(BaseModel):
    setter: LinkedRecord
    quota: int
    total: int
    draft: int
    pending: int
    approved: int
    rejected: int
    duplicates: int
    by_topic: list[CountByKey]
    by_difficulty: list[CountByKey]
    rejections: list[RejectedItem]


class TopicReadiness(BaseModel):
    id: int
    code: str
    name: str
    easy: int
    medium: int
    hard: int
    eligible: int
    setters: int
    ready: bool
    issues: list[str]


class Readiness(BaseModel):
    ready: bool
    eligible: int
    pending_review: int
    duplicates: int
    setter_capacity: int  # sum over setters of min(6, eligible questions) — must reach 90
    paper_size: int
    per_topic: int
    per_difficulty: int
    max_per_setter: int
    topics: list[TopicReadiness]
    issues: list[str]
