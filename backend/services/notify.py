"""WhatsApp notifications (Phase 6) through the Twilio WhatsApp Sandbox, with a labelled simulation.

- Messages only tell people that something needs their attention and point them to the portal.
  There is no inbound webhook: nothing can be approved or rejected by replying to a message.
- Every notice is stored in the `notifications` table, which is also the in-app inbox (bell menu).
- If Twilio isn't configured, or a person has no sandbox number in backend/.env, the notice is
  stored with status "simulated" and is shown in the UI as "Simulated — Twilio not configured".
- Real sends happen after the database transaction commits (FastAPI background task), so a slow or
  failing Twilio call never blocks or rolls back an approval.
"""

import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import settings
from models import ApprovalRound, Notification, Trustee, User

logger = logging.getLogger("kavach.notify")
TWILIO_URL = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
NOTICE = "Decisions are made only in the KAVACH portal; never reply to this message with a decision."


def mode() -> str:
    return "twilio" if settings.twilio_configured else "simulated"


def _wa(number: str) -> str:
    number = number.strip()
    return number if number.startswith("whatsapp:") else f"whatsapp:{number}"


def mask(number: str) -> str:
    n = number.replace("whatsapp:", "")
    return f"whatsapp:{n[:3]}{'*' * max(0, len(n) - 7)}{n[-4:]}" if len(n) > 7 else "whatsapp:****"


def _number_for(user: User | None) -> str:
    if user is None:
        return ""
    if user.trustee is not None:
        return settings.trustee_number_map.get(user.trustee.code.upper(), "")
    if user.role.code == "EXAM_CONTROLLER":
        return settings.twilio_controller_number
    return ""


def queue(db: Session, *, event: str, users: list[User], title: str, body: str, href: str,
          rnd: ApprovalRound | None = None) -> list[int]:
    """Record one notice per user (inside the caller's transaction). Returns the ids that need a
    real send after commit; the rest are stored as simulated."""
    to_send: list[int] = []
    text = f"KAVACH: {body}\n{settings.app_url}{href}\n{NOTICE}"
    for user in users:
        number = _number_for(user)
        live = settings.twilio_configured and bool(number)
        label = f"{user.trustee.code} {user.trustee.name}" if user.trustee else f"{user.full_name} ({user.username})"
        row = Notification(event=event, user_id=user.id, recipient=label, to_masked=mask(number) if number else "",
                           title=title, body=text, href=href, status="queued" if live else "simulated",
                           round_id=rnd.id if rnd else None, created_at=datetime.now(timezone.utc))
        if not live:
            row.error = ("Twilio not configured" if not settings.twilio_configured
                         else "No WhatsApp sandbox number configured for this person")
        db.add(row)
        db.flush()
        if live:
            to_send.append(row.id)
    return to_send


def deliver(ids: list[int]) -> None:
    """Background task: send queued notices through Twilio and record the outcome."""
    if not ids:
        return
    from database import SessionLocal  # local import: background tasks get their own session

    with SessionLocal() as db:
        for note in db.scalars(select(Notification).where(Notification.id.in_(ids))):
            user = db.get(User, note.user_id) if note.user_id else None
            number = _number_for(user)
            if not number or not settings.twilio_configured:
                note.status, note.error = "simulated", "Twilio not configured"
                continue
            try:
                resp = httpx.post(
                    TWILIO_URL.format(sid=settings.twilio_account_sid),
                    data={"From": _wa(settings.twilio_whatsapp_from), "To": _wa(number), "Body": note.body},
                    auth=(settings.twilio_account_sid, settings.twilio_auth_token), timeout=10)
                if resp.status_code in (200, 201):
                    note.status, note.provider_sid = "sent", resp.json().get("sid", "")
                    note.sent_at, note.error = datetime.now(timezone.utc), ""
                else:
                    detail = resp.json().get("message", resp.text) if resp.content else resp.reason_phrase
                    note.status, note.error = "failed", f"Twilio {resp.status_code}: {detail}"[:500]
            except httpx.HTTPError as exc:
                note.status, note.error = "failed", f"{type(exc).__name__}: {exc}"[:500]
            except ValueError as exc:  # non-JSON reply
                note.status, note.error = "failed", f"Unexpected Twilio reply: {exc}"[:500]
            if note.status == "failed":
                logger.warning("WhatsApp notice %s failed: %s", note.id, note.error)
        db.commit()


# ---------- recipients ----------

def trustee_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).join(Trustee, User.trustee_id == Trustee.id)
                           .where(User.is_active.is_(True)).order_by(Trustee.code)))


def controller_users(db: Session, rnd: ApprovalRound) -> list[User]:
    """The controller who submitted the round (or every active controller if unknown)."""
    if rnd.submitted_by_user_id:
        user = db.get(User, rnd.submitted_by_user_id)
        if user is not None and user.is_active:
            return [user]
    return [u for u in db.scalars(select(User).where(User.is_active.is_(True))) if u.role.code == "EXAM_CONTROLLER"]
