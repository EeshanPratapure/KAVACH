"""WhatsApp notifications for trustee approval (Phase 6), now sent through KAVACH TRUSTLINE (Phase 11).

- Messages only tell people that something needs their attention and point them to the portal.
  Nothing can be approved or rejected by replying (TRUSTLINE's inbound commands are read-only).
- Every notice is stored in the `notifications` table, which is also the in-app inbox (bell menu).
- If Twilio isn't configured, or a person has no number in backend/.env, the notice is stored with
  status "simulated" and is shown in the UI as "Simulated — Twilio not configured".
- Real sends happen after the database transaction commits (FastAPI background task), so a slow or
  failing provider never blocks or rolls back an approval. Retries and delivery receipts: TRUSTLINE.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import ApprovalRound, Trustee, User
from services import trustline
from services.trustline_providers import get_provider

NOTICE = trustline.NOTICE
mask = trustline.mask


def mode() -> str:
    return "twilio" if get_provider()[0].real else "simulated"


def queue(db: Session, *, event: str, users: list[User], title: str, body: str, href: str,
          rnd: ApprovalRound | None = None) -> list[int]:
    """Record one notice per user (inside the caller's transaction). Returns the ids that need a
    real send after commit (pass them to `deliver` as a background task); the rest are simulated."""
    rows = trustline.enqueue(db, event=event, users=users, title=title, body=body, href=href, category="approval",
                             rnd=rnd, dispatch=False)
    db.flush()
    return [r.id for r in rows if r.status == "queued"]


def deliver(ids: list[int]) -> None:
    """Background task: send queued notices (TRUSTLINE handles retries and receipts)."""
    trustline.deliver(ids)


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
