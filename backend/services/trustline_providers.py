"""TRUSTLINE providers (Phase 11): one small interface, three implementations.

- TwilioProvider  — real WhatsApp messages through the Twilio WhatsApp Sandbox REST API, and Twilio's
                    X-Twilio-Signature check (HMAC-SHA1 of the exact URL + sorted form fields).
- MockProvider    — no network; every message is stored as "simulated" and labelled so in the UI.
- MetaCloudProvider — interface stub for a future Meta WhatsApp Cloud API adapter. Not implemented in
                    this prototype: selecting it falls back to the mock provider, and the UI says so.
"""

import base64
import hashlib
import hmac
import uuid
from dataclasses import dataclass

import httpx

from config import settings

TWILIO_URL = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"


@dataclass
class SendResult:
    ok: bool
    sid: str = ""
    error: str = ""
    retryable: bool = False


class Provider:
    name = "base"
    real = False  # True only when messages really leave this computer

    def send(self, to: str, body: str, status_callback: str = "") -> SendResult:  # pragma: no cover
        raise NotImplementedError

    def verify(self, url: str, params: dict[str, str], signature: str) -> bool:
        return False  # no provider secret, so no webhook can be trusted


class MockProvider(Provider):
    name = "mock"

    def send(self, to: str, body: str, status_callback: str = "") -> SendResult:
        return SendResult(ok=True, sid=f"SIM{uuid.uuid4().hex[:24]}")


class MetaCloudProvider(Provider):
    """Placeholder for the Meta WhatsApp Cloud API (graph.facebook.com/{version}/{phone-id}/messages,
    X-Hub-Signature-256 webhooks). Kept as an interface only — not implemented or tested here."""

    name = "meta"
    implemented = False


class TwilioProvider(Provider):
    name = "twilio"
    real = True

    def send(self, to: str, body: str, status_callback: str = "") -> SendResult:
        data = {"From": wa(settings.twilio_whatsapp_from), "To": wa(to), "Body": body}
        if status_callback:
            data["StatusCallback"] = status_callback
        try:
            resp = httpx.post(TWILIO_URL.format(sid=settings.twilio_account_sid), data=data,
                              auth=(settings.twilio_account_sid, settings.twilio_auth_token), timeout=10)
        except httpx.HTTPError as exc:
            return SendResult(ok=False, error=f"{type(exc).__name__}: {exc}"[:500], retryable=True)
        if resp.status_code in (200, 201):
            try:
                return SendResult(ok=True, sid=str(resp.json().get("sid", "")))
            except ValueError:
                return SendResult(ok=True)
        try:
            detail = resp.json().get("message", resp.text)
        except ValueError:
            detail = resp.text or resp.reason_phrase
        # Rate limits and server errors are worth retrying; 4xx (bad number, recipient not in the
        # sandbox, wrong credentials) will not fix themselves.
        retry = resp.status_code == 429 or resp.status_code >= 500
        return SendResult(ok=False, error=f"Twilio {resp.status_code}: {detail}"[:500], retryable=retry)

    def verify(self, url: str, params: dict[str, str], signature: str) -> bool:
        if not settings.twilio_auth_token or not signature:
            return False
        return hmac.compare_digest(twilio_signature(settings.twilio_auth_token, url, params), signature)


def twilio_signature(token: str, url: str, params: dict[str, str]) -> str:
    payload = url + "".join(k + params[k] for k in sorted(params))
    return base64.b64encode(hmac.new(token.encode(), payload.encode(), hashlib.sha1).digest()).decode()


def wa(number: str) -> str:
    number = number.strip()
    return number if number.startswith("whatsapp:") else f"whatsapp:{number}"


def get_provider() -> tuple[Provider, str]:
    """The provider in use and a one-line, honest description of it."""
    choice = (settings.trustline_provider or "auto").strip().lower()
    if choice == "meta":
        return MockProvider(), ("Meta WhatsApp Cloud API is only an interface stub in this prototype — "
                                "using the mock provider; messages are simulated.")
    if choice == "mock":
        return MockProvider(), "Mock provider selected — messages are simulated and never leave this computer."
    if settings.twilio_configured:
        return TwilioProvider(), "Twilio WhatsApp Sandbox — real messages to numbers that joined the sandbox."
    if choice == "twilio":
        return MockProvider(), "Twilio selected but not configured — messages are simulated."
    return MockProvider(), "Simulated — Twilio not configured. Messages are recorded here and in each inbox only."
