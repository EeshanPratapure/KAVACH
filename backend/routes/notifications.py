"""Notification log and personal inbox (Phase 6).

- GET /api/notifications/status  — is Twilio configured, or are notices simulated?
- GET /api/notifications          — delivery log: everyone's for controllers/admin/auditors
                                    (`approvals.read` or `papers.generate`), own for trustees.
- GET /api/notifications/mine     — the signed-in user's inbox (bell menu); any role.
- POST /api/notifications/mine/read — mark the inbox read.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models import Notification, User
from schemas.approvals import NotificationOut, NotificationStatus
from services import notify
from services.auth import current_user, require

router = APIRouter(prefix="/api/notifications", tags=["notifications"])
can_view_log = require("approvals.read", "papers.generate", "papers.approve", any_of=True)


def _out(n: Notification) -> NotificationOut:
    return NotificationOut(id=n.id, event=n.event, recipient=n.recipient, to_masked=n.to_masked, title=n.title,
                           body=n.body, href=n.href, status=n.status, error=n.error, created_at=n.created_at,
                           sent_at=n.sent_at, read=n.read_at is not None)


@router.get("/status", response_model=NotificationStatus)
def status(_user: User = Depends(current_user)) -> NotificationStatus:
    recipients = len(settings.trustee_number_map) + (1 if settings.twilio_controller_number else 0)
    if notify.mode() == "twilio":
        detail = (f"Twilio WhatsApp Sandbox configured; {recipients} recipient number(s) set. People without a "
                  "number get a simulated notice.")
    else:
        detail = "Simulated — Twilio not configured. Notices are recorded here and in each person's inbox only."
    return NotificationStatus(mode=notify.mode(), configured_recipients=recipients, detail=detail)


@router.get("", response_model=list[NotificationOut])
def log(limit: int = 200, db: Session = Depends(get_db), user: User = Depends(can_view_log)) -> list[NotificationOut]:
    q = select(Notification).order_by(Notification.id.desc()).limit(max(1, min(limit, 500)))
    if not (user.can("approvals.read") or user.can("papers.generate")):
        q = q.where(Notification.user_id == user.id)  # trustees: only their own notices
    elif not user.can("audit.read"):
        q = q.where(Notification.category != "security")  # TRUSTLINE incidents: auditors and admins only
    return [_out(n) for n in db.scalars(q)]


@router.get("/mine", response_model=list[NotificationOut])
def mine(db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[NotificationOut]:
    return [_out(n) for n in db.scalars(select(Notification).where(Notification.user_id == user.id)
                                        .order_by(Notification.id.desc()).limit(30))]


@router.post("/mine/read", status_code=204)
def mark_read(db: Session = Depends(get_db), user: User = Depends(current_user)) -> Response:
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
               .values(read_at=datetime.now(timezone.utc)))
    db.commit()
    return Response(status_code=204)
