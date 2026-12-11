"""KAVACH TRUSTLINE (Phase 11): WhatsApp notifications, delivery tracking, retries and read-only commands.

Rules that keep it safe:
- WhatsApp never approves, rejects or releases anything. Messages only point people to the portal,
  and inbound commands are read-only. "APPROVE …" style replies are refused and logged.
- Messages carry codes, counts and links only: never paper content, keys, capsules or review tokens.
- Every message is stored in `notifications` (also the in-app inbox) inside the caller's transaction and
  sent only after that transaction commits, in a background thread. A slow or failing provider can
  therefore never block, delay or roll back an approval, a distribution or an AIRLOCK step.
- Numbers live only in backend/.env. Inbound senders are recognised by those numbers; unknown or
  shared numbers get no information.
"""

import asyncio
import logging
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from config import settings
from models import ApprovalRound, Notification, Trustee, TrusteeDecision, User
from services.trustline_providers import get_provider

logger = logging.getLogger("kavach.trustline")
NOTICE = "Decisions are made only in the KAVACH portal; never reply to this message with a decision."
RETRY_DELAYS = (30, 120, 600)  # seconds before the 2nd, 3rd, 4th attempt
PENDING = ("queued", "retrying")
SENT = ("sent", "delivered", "read")
_RANK = {"queued": 0, "retrying": 0, "sent": 1, "delivered": 2, "read": 3}


def now() -> datetime:
    return datetime.now(timezone.utc)


def aware(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=timezone.utc) if value is not None and value.tzinfo is None else value


# ---------- numbers ----------

def normalise(number: str) -> str:
    n = number.replace("whatsapp:", "").strip()
    digits = "".join(ch for ch in n if ch.isdigit())
    return f"+{digits}" if digits else ""


def mask(number: str) -> str:
    n = normalise(number)
    return f"whatsapp:{n[:3]}{'*' * max(0, len(n) - 7)}{n[-4:]}" if len(n) > 7 else "whatsapp:****"


def number_for(user: User | None) -> str:
    """The WhatsApp number configured for this account in backend/.env, or ""."""
    if user is None:
        return ""
    number = settings.trustline_number_map.get(user.username.lower(), "")
    if not number and user.trustee is not None:
        number = settings.trustee_number_map.get(user.trustee.code.upper(), "")
    if not number and user.role.code == "EXAM_CONTROLLER":
        number = settings.twilio_controller_number
    return normalise(number) if number else ""


def configured_recipients() -> int:
    return len({normalise(n) for n in [*settings.trustline_number_map.values(), *settings.trustee_number_map.values(),
                                       settings.twilio_controller_number] if n})


def users_for_number(db: Session, number: str) -> list[User]:
    """Active accounts whose configured number is this one (normally exactly one)."""
    target = normalise(number)
    if not target:
        return []
    usernames = [u for u, n in settings.trustline_number_map.items() if normalise(n) == target]
    codes = [c for c, n in settings.trustee_number_map.items() if normalise(n) == target]
    found: dict[int, User] = {}
    if usernames:
        for u in db.scalars(select(User).where(func.lower(User.username).in_(usernames))):
            found[u.id] = u
    if codes:
        for u in db.scalars(select(User).join(Trustee, User.trustee_id == Trustee.id).where(Trustee.code.in_(codes))):
            found[u.id] = u
    if settings.twilio_controller_number and normalise(settings.twilio_controller_number) == target:
        for u in db.scalars(select(User).where(User.is_active.is_(True))):
            if u.role.code == "EXAM_CONTROLLER":
                found[u.id] = u
    # A user's own username entry wins over the shared settings, so check the number really is theirs.
    return [u for u in found.values() if u.is_active and number_for(u) == target]


def linked_users(db: Session) -> list[User]:
    """Every active account with a WhatsApp number configured — one account per distinct number."""
    numbers = {normalise(n) for n in [*settings.trustline_number_map.values(), *settings.trustee_number_map.values(),
                                      settings.twilio_controller_number] if n}
    by_number: dict[str, User] = {}
    for number in sorted(numbers):
        for user in sorted(users_for_number(db, number), key=lambda u: u.id):
            by_number.setdefault(number, user)
    return list(by_number.values())


def label(user: User) -> str:
    return f"{user.trustee.code} {user.trustee.name}" if user.trustee else f"{user.full_name} ({user.username})"


def compose(body: str, href: str = "") -> str:
    link = f"\n{settings.app_url}{href}" if href else ""
    return f"KAVACH: {body}{link}\n{NOTICE}"


def callback_url() -> str:
    base = settings.trustline_public_url.strip().rstrip("/")
    return f"{base}/api/trustline/webhook/status" if base else ""


# ---------- queueing (inside the caller's transaction) ----------

def enqueue(db: Session, *, event: str, users: list[User], title: str, body: str, href: str = "",
            category: str = "", rnd: ApprovalRound | None = None, dedupe_key: str = "",
            dedupe_minutes: int | None = None, whatsapp: bool = True, dispatch: bool = True) -> list[Notification]:
    """Store one message per user. Real sends happen after commit (see _after_commit).
    `dedupe_key` (+ user id) stops the same event reaching the same person twice — for ever, or only
    within `dedupe_minutes`."""
    unique = list({u.id: u for u in users if u is not None and u.is_active}.values())
    if not unique:
        return []
    keys = {u.id: f"{dedupe_key}:{u.id}" for u in unique} if dedupe_key else {}
    if keys:
        q = select(Notification.dedupe_key).where(Notification.dedupe_key.in_(list(keys.values())))
        if dedupe_minutes is not None:
            q = q.where(Notification.created_at >= now() - timedelta(minutes=dedupe_minutes))
        seen = set(db.scalars(q))
        unique = [u for u in unique if keys[u.id] not in seen]
    provider, _detail = get_provider()
    text = compose(body, href)
    rows: list[Notification] = []
    for user in unique:
        number = number_for(user)
        row = Notification(event=event, user_id=user.id, recipient=label(user), to_masked=mask(number) if number else "",
                           title=title[:160], body=text, href=href, category=category,
                           round_id=rnd.id if rnd else None, created_at=now(), dedupe_key=keys.get(user.id, ""))
        if not whatsapp:
            row.status, row.provider = "in_app", ""
        elif provider.real and number:
            row.status, row.provider = "queued", provider.name
        else:
            row.status, row.provider, row.status_at = "simulated", "mock", now()
            row.error = ("Twilio not configured" if not provider.real
                         else "No WhatsApp number configured for this person")
        db.add(row)
        rows.append(row)
    if dispatch and any(r.status == "queued" for r in rows):
        db.info.setdefault("trustline_pending", []).extend(r for r in rows if r.status == "queued")
    return rows


@event.listens_for(Session, "after_commit")
def _after_commit(session: Session) -> None:
    if session.in_nested_transaction():
        return  # SQLAlchemy also fires this when a SAVEPOINT is released; send only after the real commit
    rows = session.info.pop("trustline_pending", None)
    if rows:
        ids = [r.id for r in rows if r.id]
        if ids:
            dispatcher(ids)


@event.listens_for(Session, "after_rollback")
def _after_rollback(session: Session) -> None:
    if session.in_nested_transaction():
        return  # a rolled-back SAVEPOINT (trustline_rules) trims its own messages
    session.info.pop("trustline_pending", None)


def _thread_dispatch(ids: list[int]) -> None:
    threading.Thread(target=deliver, args=(ids,), daemon=True, name="trustline-send").start()


dispatcher = _thread_dispatch  # tests swap this for a synchronous call


# ---------- delivery (own session, never the caller's) ----------

def deliver(ids: list[int]) -> None:
    """Send queued messages and record the outcome. Never raises."""
    if not ids:
        return
    from database import SessionLocal  # local import: runs in a background thread with its own session

    try:
        with SessionLocal() as db:
            for note in db.scalars(select(Notification).where(Notification.id.in_(ids), Notification.status.in_(PENDING))):
                attempt(db, note)
            db.commit()
    except Exception:  # noqa: BLE001 — a notification problem must never surface anywhere else
        logger.exception("TRUSTLINE delivery failed")


def attempt(db: Session, note: Notification) -> None:
    provider, _detail = get_provider()
    user = db.get(User, note.user_id) if note.user_id else None
    number = number_for(user)
    if not provider.real or not number:
        note.status, note.provider, note.status_at = "simulated", "mock", now()
        note.error = "Twilio not configured" if not provider.real else "No WhatsApp number configured for this person"
        return
    note.attempts = (note.attempts or 0) + 1
    note.provider = provider.name
    result = provider.send(number, note.body, callback_url())
    note.status_at = now()
    if result.ok:
        note.status, note.provider_sid, note.sent_at, note.error = "sent", result.sid, now(), ""
        note.next_attempt_at = None
        return
    note.error = result.error
    if result.retryable and note.attempts < settings.trustline_max_attempts:
        note.status = "retrying"
        note.next_attempt_at = now() + timedelta(seconds=RETRY_DELAYS[min(note.attempts - 1, len(RETRY_DELAYS) - 1)])
        return
    note.status, note.next_attempt_at = "failed", None
    logger.warning("TRUSTLINE message %s failed: %s", note.id, note.error)
    if not note.event.startswith("trustline."):  # never report a failure about a failure
        admins = [u for u in db.scalars(select(User).where(User.is_active.is_(True))) if u.role.code == "SUPER_ADMIN"]
        enqueue(db, event="trustline.failure", users=admins, title="WhatsApp message failed",
                body=f"A TRUSTLINE message to {note.recipient} could not be delivered: {note.error[:160]}",
                href="/", category="integration", dedupe_key="trustline.failure", dedupe_minutes=30,
                whatsapp=False, dispatch=False)


def retry_due(db: Session, *, include_failed: bool = False) -> int:
    """Send messages whose retry time has come (and, when asked, failed ones again). Returns how many."""
    q = select(Notification).where(Notification.status == "retrying", Notification.next_attempt_at <= now())
    notes = list(db.scalars(q))
    if include_failed:
        notes += list(db.scalars(select(Notification).where(Notification.status == "failed",
                                                            Notification.event.not_like("trustline.%"))
                                 .order_by(Notification.id.desc()).limit(50)))
        for n in notes:
            if n.status == "failed":
                n.attempts = 0
    for n in notes:
        attempt(db, n)
    db.commit()
    return len(notes)


# ---------- trustee reminders ----------

def pending_trustees(db: Session, rnd: ApprovalRound) -> list[User]:
    decided = set(db.scalars(select(TrusteeDecision.trustee_id).where(TrusteeDecision.round_id == rnd.id)))
    return [u for u in db.scalars(select(User).join(Trustee, User.trustee_id == Trustee.id)
                                  .where(User.is_active.is_(True)).order_by(Trustee.code))
            if u.trustee_id not in decided]


def send_reminders(db: Session, *, older_than_hours: float | None = None) -> int:
    """Remind trustees who have not decided on an open round. Automatic reminders go once per round;
    manual ones at most once an hour."""
    count = 0
    for rnd in db.scalars(select(ApprovalRound).where(ApprovalRound.status == "open")):
        if older_than_hours is not None and aware(rnd.submitted_at) > now() - timedelta(hours=older_than_hours):
            continue
        auto = older_than_hours is not None
        rows = enqueue(db, event="reminder", users=pending_trustees(db, rnd), title=f"Reminder: {rnd.paper.code}",
                       body=f"Reminder: paper {rnd.paper.code} (round {rnd.code}, package {rnd.package_sha256[:12]}…) "
                            "still awaits your trustee review.",
                       href="/trustee", category="approval", rnd=rnd,
                       dedupe_key=f"reminder{'' if auto else '-manual'}:{rnd.code}",
                       dedupe_minutes=None if auto else 60)
        count += len(rows)
    return count


# ---------- background loop ----------

def worker_tick() -> None:
    from database import SessionLocal

    try:
        with SessionLocal() as db:
            send_reminders(db, older_than_hours=settings.trustline_reminder_hours)
            db.commit()
            retry_due(db)
    except Exception:  # noqa: BLE001
        logger.exception("TRUSTLINE worker tick failed")


def start_worker() -> asyncio.Task | None:
    if settings.trustline_worker_seconds <= 0:
        return None

    async def loop() -> None:
        while True:
            await asyncio.sleep(settings.trustline_worker_seconds)
            await asyncio.to_thread(worker_tick)

    return asyncio.create_task(loop())


# ---------- delivery receipts ----------

def apply_status(db: Session, sid: str, status: str, error_code: str = "") -> bool:
    """Apply a provider delivery receipt; never moves a message backwards (read → delivered)."""
    note = db.scalar(select(Notification).where(Notification.provider_sid == sid)) if sid else None
    if note is None:
        return False
    status = status.lower()
    when = now()
    if status in ("failed", "undelivered"):
        if note.status not in ("delivered", "read"):
            note.status, note.error = "failed", f"Twilio reported {status}" + (f" (error {error_code})" if error_code else "")
    elif status in ("delivered", "read", "sent"):
        # A late "sent" never undoes a failure; "delivered"/"read" are proof it arrived after all.
        overrides_failure = note.status == "failed" and status in ("delivered", "read")
        if overrides_failure or (note.status != "failed" and _RANK.get(status, 0) > _RANK.get(note.status, 0)):
            note.status = status
            if status in ("delivered", "read") and note.delivered_at is None:
                note.delivered_at = when
    note.status_at = when
    return True
