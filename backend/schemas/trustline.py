"""KAVACH TRUSTLINE (Phase 11) response and request models."""

from typing import Literal

from pydantic import BaseModel, Field

from schemas.system import UtcDatetime


class TrustlineCounts(BaseModel):
    total: int
    sent: int  # accepted by the provider (includes delivered and read)
    delivered: int  # delivery receipt received (includes read)
    failed: int
    pending: int  # queued or waiting to retry
    simulated: int
    in_app: int


class WebhookStatus(BaseModel):
    enabled: bool  # only with a real provider: unsigned webhooks are never accepted
    public_url_set: bool
    inbound_path: str
    status_path: str
    receipts_enabled: bool
    last_inbound_at: UtcDatetime | None
    last_status_at: UtcDatetime | None
    rejected_24h: int
    duplicates_24h: int


class TrustlineStatus(BaseModel):
    provider: Literal["twilio", "mock"]
    live: bool
    detail: str
    configured_recipients: int
    counts: TrustlineCounts
    webhook: WebhookStatus
    worker_seconds: int
    max_attempts: int
    reminder_hours: int
    can_manage: bool
    can_remind: bool


class TrustlineMessage(BaseModel):
    id: int
    event: str
    category: str
    recipient: str
    to_masked: str
    title: str
    body: str
    href: str
    status: str
    provider: str
    attempts: int
    error: str
    created_at: UtcDatetime
    sent_at: UtcDatetime | None
    delivered_at: UtcDatetime | None
    next_attempt_at: UtcDatetime | None


class TrustlineEventOut(BaseModel):
    id: int
    kind: str
    provider: str
    from_masked: str
    user: str | None
    command: str
    outcome: str
    detail: str
    received_at: UtcDatetime


class TestMessageRequest(BaseModel):
    user_id: int | None = None  # None = the signed-in user


class SimulateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200)


class SimulateResult(BaseModel):
    command: str
    outcome: str
    reply: str
    simulated: bool = True


class CountResult(BaseModel):
    count: int
    detail: str
