"""Sign-in, sessions and permission checks (Phase 4).

How it works
- POST /api/auth/login checks the scrypt password hash and creates a server-side session.
- The browser receives a random 256-bit session token in an httpOnly cookie (JavaScript cannot
  read it). API clients and tests may send it as "Authorization: Bearer <token>" instead.
- Only SHA-256(token) is stored, sessions expire after SESSION_HOURS and are revoked on logout.
- Every protected route declares the permission it needs with `require("perm")`; the check runs on
  the server, so hiding a button in the UI is never the only protection.
- Repeated failed logins lock that username for a while (in-memory; resets on restart).

Prototype limits (stated honestly): no MFA, no password-reset e-mail, single-process lockout memory.
"""

import secrets
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models import User, UserSession
from utils.hashing import sha256_hex

COOKIE_NAME = "kavach_session"
MAX_FAILURES = 5
LOCK_SECONDS = 15 * 60

_failures: dict[str, list[float]] = {}
_lock = threading.Lock()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ---------------- Login throttling ----------------

def seconds_locked(username: str) -> int:
    with _lock:
        recent = [t for t in _failures.get(username, []) if time.monotonic() - t < LOCK_SECONDS]
        _failures[username] = recent
        if len(recent) >= MAX_FAILURES:
            return int(LOCK_SECONDS - (time.monotonic() - recent[0])) + 1
        return 0


def record_failure(username: str) -> int:
    """Remember a failed attempt; returns how many attempts remain before the lock."""
    with _lock:
        _failures.setdefault(username, []).append(time.monotonic())
        return max(0, MAX_FAILURES - len(_failures[username]))


def clear_failures(username: str) -> None:
    with _lock:
        _failures.pop(username, None)


# ---------------- Sessions ----------------

def create_session(db: Session, user: User, user_agent: str = "") -> tuple[str, UserSession]:
    token = secrets.token_urlsafe(32)
    session = UserSession(
        user_id=user.id,
        token_hash=sha256_hex(token),
        created_at=utcnow(),
        expires_at=utcnow() + timedelta(hours=settings.session_hours),
        user_agent=user_agent[:200],
    )
    db.add(session)
    user.last_login_at = utcnow()
    db.flush()
    return token, session


def _token_from(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return request.cookies.get(COOKIE_NAME)


def find_session(db: Session, token: str | None) -> UserSession | None:
    if not token:
        return None
    s = db.scalar(select(UserSession).where(UserSession.token_hash == sha256_hex(token)))
    if s is None or s.revoked_at is not None or _aware(s.expires_at) <= utcnow():
        return None
    if not s.user.is_active:
        return None
    return s


def current_session(request: Request, db: Session = Depends(get_db)) -> UserSession:
    s = find_session(db, _token_from(request))
    if s is None:
        raise HTTPException(401, "Please sign in to continue.", headers={"WWW-Authenticate": "Bearer"})
    return s


def current_user(session: UserSession = Depends(current_session)) -> User:
    return session.user


def require(*permissions: str, any_of: bool = False) -> Callable[..., User]:
    """Dependency factory: the signed-in user must hold every listed permission
    (or at least one of them when any_of=True)."""

    def checker(user: User = Depends(current_user)) -> User:
        held = user.permission_codes
        ok = any(p in held for p in permissions) if any_of else all(p in held for p in permissions)
        if not ok:
            raise HTTPException(403, f"Your role ({user.role.name}) is not allowed to do this.")
        return user

    return checker


def actor_label(user: User) -> str:
    """How a user appears in the audit log, e.g. 'controller (Exam Controller)'."""
    return f"{user.username} ({user.role.name})"
