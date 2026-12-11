"""KAVACH TRUSTLINE (Phase 11): WhatsApp status, history, tests and the two provider webhooks.

Portal endpoints (signed in):
- GET  /api/trustline/status     provider, counts, webhook health          trustline.read
- GET  /api/trustline/messages   history (view = all|pending|failed|incidents) trustline.read
- GET  /api/trustline/events     inbound commands, receipts, refused calls  trustline.read
- POST /api/trustline/simulate   try a command as yourself (nothing is sent) trustline.read
- POST /api/trustline/test       test message to a registered account      trustline.manage
- POST /api/trustline/retry      retry failed / due messages now           trustline.manage
- POST /api/trustline/reminders  remind trustees who have not decided      papers.generate
Provider webhooks (no session; Twilio's X-Twilio-Signature is required and checked):
- POST /api/trustline/webhook/inbound   read-only commands, answered with TwiML
- POST /api/trustline/webhook/status    delivery receipts (sent / delivered / read / failed)
"""

import uuid
from datetime import timedelta
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config import settings
from database import get_db, transaction
from models import Notification, TrustlineEvent, User
from schemas.trustline import (CountResult, SimulateRequest, SimulateResult, TestMessageRequest, TrustlineCounts,
                               TrustlineEventOut, TrustlineMessage, TrustlineStatus, WebhookStatus)
from services import trustline as tl
from services.audit import log_event
from services.auth import actor_label, require
from services.trustline_commands import answer
from services.trustline_providers import get_provider

router = APIRouter(prefix="/api/trustline", tags=["trustline"])
INBOUND_PATH = "/api/trustline/webhook/inbound"
STATUS_PATH = "/api/trustline/webhook/status"
EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'


def _msg(n: Notification) -> TrustlineMessage:
    return TrustlineMessage(id=n.id, event=n.event, category=n.category or "", recipient=n.recipient,
                            to_masked=n.to_masked, title=n.title, body=n.body, href=n.href, status=n.status,
                            provider=n.provider or "", attempts=n.attempts or 0, error=n.error, created_at=n.created_at,
                            sent_at=n.sent_at, delivered_at=n.delivered_at, next_attempt_at=n.next_attempt_at)


def _visible(q, user: User):
    """Security incidents are for people who may read the audit log (Audit Officer, Super Admin)."""
    return q if user.can("audit.read") else q.where(Notification.category != "security")


# ---------- portal ----------

@router.get("/status", response_model=TrustlineStatus)
def status(db: Session = Depends(get_db), user: User = Depends(require("trustline.read"))) -> TrustlineStatus:
    provider, detail = get_provider()
    by_status = dict(db.execute(_visible(select(Notification.status, func.count()), user).group_by(Notification.status)).all())
    count = lambda *names: sum(by_status.get(s, 0) for s in names)  # noqa: E731
    since = tl.now() - timedelta(hours=24)
    last = lambda kind: db.scalar(select(func.max(TrustlineEvent.received_at)).where(TrustlineEvent.kind == kind))  # noqa: E731
    recent = lambda kind: db.scalar(select(func.count()).select_from(TrustlineEvent).where(  # noqa: E731
        TrustlineEvent.kind == kind, TrustlineEvent.received_at >= since)) or 0
    public = bool(settings.trustline_public_url.strip())
    return TrustlineStatus(
        provider=provider.name, live=provider.real, detail=detail, configured_recipients=tl.configured_recipients(),
        counts=TrustlineCounts(total=sum(by_status.values()), sent=count("sent", "delivered", "read", "replied"),
                               delivered=count("delivered", "read"), failed=count("failed"),
                               pending=count("queued", "retrying"), simulated=count("simulated"), in_app=count("in_app")),
        webhook=WebhookStatus(enabled=provider.real, public_url_set=public, inbound_path=INBOUND_PATH,
                              status_path=STATUS_PATH, receipts_enabled=provider.real and public,
                              last_inbound_at=last("inbound"), last_status_at=last("status"),
                              rejected_24h=recent("rejected"), duplicates_24h=recent("duplicate")),
        worker_seconds=settings.trustline_worker_seconds, max_attempts=settings.trustline_max_attempts,
        reminder_hours=settings.trustline_reminder_hours, can_manage=user.can("trustline.manage"),
        can_remind=user.can("papers.generate"))


@router.get("/messages", response_model=list[TrustlineMessage])
def messages(view: str = "all", limit: int = 30, db: Session = Depends(get_db),
             user: User = Depends(require("trustline.read"))) -> list[TrustlineMessage]:
    q = _visible(select(Notification), user)
    if view == "pending":
        q = q.where(Notification.status.in_(tl.PENDING))
    elif view == "failed":
        q = q.where(Notification.status == "failed")
    elif view == "incidents":
        if not user.can("audit.read"):
            raise HTTPException(403, "Security incidents are visible to the Audit Officer and Super Admin only.")
        q = q.where(Notification.category == "security")
    elif view != "all":
        raise HTTPException(422, "view must be all, pending, failed or incidents.")
    rows = db.scalars(q.order_by(Notification.id.desc()).limit(max(1, min(limit, 100))))
    return [_msg(n) for n in rows]


@router.get("/events", response_model=list[TrustlineEventOut])
def events(limit: int = 20, db: Session = Depends(get_db),
           _user: User = Depends(require("trustline.read"))) -> list[TrustlineEventOut]:
    rows = list(db.scalars(select(TrustlineEvent).order_by(TrustlineEvent.id.desc()).limit(max(1, min(limit, 100)))))
    names = {u.id: u.username for u in db.scalars(select(User).where(User.id.in_({r.user_id for r in rows if r.user_id})))}
    return [TrustlineEventOut(id=r.id, kind=r.kind, provider=r.provider, from_masked=r.from_masked,
                              user=names.get(r.user_id) if r.user_id else None, command=r.command, outcome=r.outcome,
                              detail=r.detail, received_at=r.received_at) for r in rows]


@router.post("/simulate", response_model=SimulateResult)
def simulate(data: SimulateRequest, db: Session = Depends(get_db),
             user: User = Depends(require("trustline.read"))) -> SimulateResult:
    """Run an inbound command as the signed-in user, with their own permissions. Nothing is sent."""
    command, reply, outcome = answer(db, user, data.text)
    with transaction(db):
        db.add(TrustlineEvent(kind="simulated", provider="portal", ref=uuid.uuid4().hex, user_id=user.id,
                              command=command[:40], outcome=outcome))
        log_event(db, category="trustline", action="TRUSTLINE command simulated", actor=actor_label(user),
                  target=command, details={"outcome": outcome}, commit=False)
    return SimulateResult(command=command, outcome=outcome, reply=reply)


@router.post("/test", response_model=TrustlineMessage, status_code=201)
def test_message(data: TestMessageRequest, db: Session = Depends(get_db),
                 user: User = Depends(require("trustline.manage"))) -> TrustlineMessage:
    target = user if data.user_id is None else db.get(User, data.user_id)
    if target is None or not target.is_active:
        raise HTTPException(404, "No active account with that id.")
    with transaction(db):
        rows = tl.enqueue(db, event="trustline.test", users=[target], title="TRUSTLINE test message",
                          body=f"TRUSTLINE test message requested by {user.username}. No action is needed.",
                          category="integration")
        log_event(db, category="trustline", action="TRUSTLINE test message sent", actor=actor_label(user),
                  target=target.username, details={"status": rows[0].status, "to": rows[0].to_masked}, commit=False)
    return _msg(rows[0])


@router.post("/test-all", response_model=list[TrustlineMessage], status_code=201)
def test_message_all(db: Session = Depends(get_db),
                     user: User = Depends(require("trustline.manage"))) -> list[TrustlineMessage]:
    """One test message to every linked WhatsApp number (each phone that joined the sandbox and is listed in
    TRUSTLINE_NUMBERS), so an admin can check them all at once."""
    targets = tl.linked_users(db)
    if not targets:
        raise HTTPException(409, "No WhatsApp numbers are linked. Add them to TRUSTLINE_NUMBERS in backend/.env.")
    with transaction(db):
        rows = tl.enqueue(db, event="trustline.test", users=targets, title="TRUSTLINE test message",
                          body=f"TRUSTLINE test message requested by {user.username}. No action is needed.",
                          category="integration")
        log_event(db, category="trustline", action="TRUSTLINE test message sent", actor=actor_label(user),
                  target=", ".join(t.username for t in targets),
                  details={"recipients": len(rows), "to": [r.to_masked for r in rows]}, commit=False)
    return [_msg(r) for r in rows]


@router.post("/retry", response_model=CountResult)
def retry(db: Session = Depends(get_db), user: User = Depends(require("trustline.manage"))) -> CountResult:
    n = tl.retry_due(db, include_failed=True)
    log_event(db, category="trustline", action="TRUSTLINE messages retried", actor=actor_label(user),
              target="TRUSTLINE", details={"count": n})
    return CountResult(count=n, detail=f"{n} message(s) retried." if n else "Nothing to retry.")


@router.post("/reminders", response_model=CountResult)
def reminders(db: Session = Depends(get_db), user: User = Depends(require("papers.generate"))) -> CountResult:
    with transaction(db):
        n = tl.send_reminders(db)
        if n:
            log_event(db, category="approval", action="Trustee reminders sent", actor=actor_label(user),
                      target="open approval rounds", details={"count": n}, commit=False)
    return CountResult(count=n, detail=f"Reminded {n} trustee(s)." if n
                       else "No trustee is waiting, or they were reminded in the last hour.")


# ---------- provider webhooks ----------

def _signed_url(request: Request) -> str:
    """The URL Twilio signed: the public address when we sit behind a tunnel, else the request URL."""
    base = settings.trustline_public_url.strip().rstrip("/")
    if not base:
        return str(request.url)
    return base + request.url.path + (f"?{request.url.query}" if request.url.query else "")


async def _verified_form(request: Request, db: Session, kind: str) -> dict[str, str]:
    provider, _ = get_provider()
    if not provider.real:
        raise HTTPException(503, "TRUSTLINE webhooks are off: Twilio is not configured (mock mode).")
    form = {k: str(v) for k, v in (await request.form()).items()}
    if not provider.verify(_signed_url(request), form, request.headers.get("X-Twilio-Signature", "")):
        await run_in_threadpool(_reject, db, kind, form)
        raise HTTPException(403, "Webhook signature is missing or invalid.")
    return form


def _reject(db: Session, kind: str, form: dict[str, str]) -> None:
    with transaction(db):
        db.add(TrustlineEvent(kind="rejected", provider="twilio", ref=uuid.uuid4().hex,
                              from_masked=tl.mask(form.get("From", "")) if form.get("From") else "",
                              outcome="bad_signature", detail=kind))
        log_event(db, category="security", action="TRUSTLINE webhook signature rejected", actor="TRUSTLINE webhook",
                  target=kind, severity="warning", details={"webhook": kind}, commit=False)


def _duplicate(db: Session, kind: str, ref: str) -> bool:
    if db.scalar(select(TrustlineEvent.id).where(TrustlineEvent.kind == kind, TrustlineEvent.ref == ref)) is None:
        return False
    with transaction(db):
        db.add(TrustlineEvent(kind="duplicate", provider="twilio", ref=uuid.uuid4().hex, outcome="ignored",
                              detail=f"{kind} {ref}"[:300]))
    return True


def _handle_inbound(db: Session, form: dict[str, str]) -> str:
    sid = form.get("MessageSid") or form.get("SmsSid") or ""
    if not sid:
        raise HTTPException(400, "MessageSid is required.")
    if _duplicate(db, "inbound", sid):
        return EMPTY_TWIML  # Twilio retried a message we already answered: never answer twice
    sender = form.get("From", "")
    masked = tl.mask(sender)
    users = tl.users_for_number(db, sender)
    with transaction(db):
        if len(users) != 1:
            outcome = "unknown_sender" if not users else "ambiguous_sender"
            reply = ("This number is not registered with KAVACH TRUSTLINE." if not users else
                     "This number is linked to more than one KAVACH account, so TRUSTLINE cannot answer. "
                     "Ask the administrator to fix the number list.")
            command, user = "", None
            log_event(db, category="security" if not users else "trustline",
                      action="TRUSTLINE message from unregistered number" if not users else "TRUSTLINE sender ambiguous",
                      actor="TRUSTLINE webhook", target=masked, severity="warning",
                      details={"accounts": len(users)}, commit=False)
        else:
            user = users[0]
            command, reply, outcome = answer(db, user, form.get("Body", ""))
            if outcome == "decision_refused":
                log_event(db, category="security", action="TRUSTLINE decision by message refused",
                          actor=actor_label(user), target=masked, severity="warning",
                          details={"note": "WhatsApp cannot approve or reject papers"}, commit=False)
            elif outcome == "refused_centre":
                log_event(db, category="security", action="TRUSTLINE centre query refused: wrong centre",
                          actor=actor_label(user), target=user.centre.code if user.centre else "", severity="warning",
                          details={"command": command}, commit=False)
            else:
                log_event(db, category="trustline", action="TRUSTLINE command answered", actor=actor_label(user),
                          target=command or "HELP", details={"outcome": outcome, "from": masked}, commit=False)
        db.add(TrustlineEvent(kind="inbound", provider="twilio", ref=sid[:80], from_masked=masked,
                              user_id=user.id if user else None, command=command[:40], outcome=outcome))
        db.add(Notification(event="command_reply", user_id=None, recipient=tl.label(user) if user else masked,
                            to_masked=masked, title=f"Reply to {command or 'message'}", body=reply, status="replied",
                            provider="twilio", category="trustline", created_at=tl.now(), sent_at=tl.now()))
    return f'<?xml version="1.0" encoding="UTF-8"?><Response><Message>{escape(reply)}</Message></Response>'


def _handle_status(db: Session, form: dict[str, str]) -> None:
    sid, state = form.get("MessageSid", ""), form.get("MessageStatus", "").lower()
    if not sid or not state:
        raise HTTPException(400, "MessageSid and MessageStatus are required.")
    if _duplicate(db, "status", f"{sid}:{state}"[:80]):
        return
    with transaction(db):
        applied = tl.apply_status(db, sid, state, form.get("ErrorCode", ""))
        db.add(TrustlineEvent(kind="status", provider="twilio", ref=f"{sid}:{state}"[:80],
                              outcome="applied" if applied else "unknown_message", detail=state[:40]))


@router.post(INBOUND_PATH.removeprefix("/api/trustline"))
async def webhook_inbound(request: Request, db: Session = Depends(get_db)) -> Response:
    form = await _verified_form(request, db, "inbound")
    twiml = await run_in_threadpool(_handle_inbound, db, form)
    return Response(content=twiml, media_type="application/xml")


@router.post(STATUS_PATH.removeprefix("/api/trustline"), status_code=204)
async def webhook_status(request: Request, db: Session = Depends(get_db)) -> Response:
    form = await _verified_form(request, db, "status")
    await run_in_threadpool(_handle_status, db, form)
    return Response(status_code=204)
