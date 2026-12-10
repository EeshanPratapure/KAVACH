"""Sign-in endpoints (Phase 4): login, logout, current user and password change."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models import User, UserSession
from schemas.auth import ChangePasswordRequest, LinkedRecord, LoginRequest, RoleInfo, SessionOut, UserOut
from services.audit import log_event
from services.auth import (
    COOKIE_NAME,
    actor_label,
    clear_failures,
    create_session,
    current_session,
    current_user,
    record_failure,
    seconds_locked,
)
from utils.passwords import burn_time, hash_password, verify_password
from utils.roles import HOME_PATH

router = APIRouter(prefix="/api/auth", tags=["auth"])


def user_out(user: User) -> UserOut:
    s, t, c = user.setter, user.trustee, user.centre
    return UserOut(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        role=RoleInfo(code=user.role.code, name=user.role.name, description=user.role.description),
        permissions=sorted(user.permission_codes),
        home=HOME_PATH.get(user.role.code, "/"),
        setter=LinkedRecord(id=s.id, code=s.code, name=s.name, detail=s.institution) if s else None,
        trustee=LinkedRecord(id=t.id, code=t.code, name=t.name, detail=t.designation) if t else None,
        centre=LinkedRecord(id=c.id, code=c.code, name=c.name, detail=f"{c.city} · {c.mode}") if c else None,
        last_login_at=user.last_login_at,
    )


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME, token, max_age=settings.session_hours * 3600, httponly=True,
        samesite="lax", secure=settings.session_cookie_secure, path="/",
    )


@router.post("/login", response_model=SessionOut)
def login(data: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> SessionOut:
    username = data.username.strip().lower()
    wait = seconds_locked(username)
    if wait:
        raise HTTPException(429, f"Too many failed attempts. Try again in {max(1, wait // 60)} minute(s).")

    user = db.scalar(select(User).where(User.username == username))
    if user is None:
        burn_time(data.password)  # same cost as a real check, so timing doesn't reveal valid usernames
    ok = user is not None and user.is_active and verify_password(data.password, user.password_hash)
    if not ok:
        left = record_failure(username)
        log_event(db, category="security", action="Sign-in failed", actor=username[:40] or "(blank)",
                  target="KAVACH portal", severity="warning",
                  details={"reason": "inactive account" if user is not None and not user.is_active
                           else "wrong username or password"})
        detail = "Incorrect username or password."
        if left <= 2:
            detail += f" {left} attempt(s) left before a 15-minute lock." if left else " Account locked for 15 minutes."
        raise HTTPException(401, detail)

    clear_failures(username)
    token, session = create_session(db, user, request.headers.get("user-agent", ""))
    log_event(db, category="security", action="Signed in", actor=actor_label(user), target="KAVACH portal",
              commit=False)
    db.commit()
    _set_cookie(response, token)
    return SessionOut(user=user_out(user), expires_at=session.expires_at)


@router.post("/logout", status_code=204)
def logout(request: Request, db: Session = Depends(get_db)) -> Response:
    from services.auth import find_session, _token_from  # noqa: PLC0415 — local helpers

    session = find_session(db, _token_from(request))
    if session is not None:
        session.revoked_at = datetime.now(timezone.utc)
        log_event(db, category="security", action="Signed out", actor=actor_label(session.user),
                  target="KAVACH portal", commit=False)
        db.commit()
    response = Response(status_code=204)
    response.delete_cookie(COOKIE_NAME, path="/")
    return response


@router.get("/me", response_model=SessionOut)
def me(session: UserSession = Depends(current_session)) -> SessionOut:
    return SessionOut(user=user_out(session.user), expires_at=session.expires_at)


@router.post("/change-password", status_code=204)
def change_password(data: ChangePasswordRequest, session: UserSession = Depends(current_session),
                    user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(400, "Your current password is incorrect.")
    if data.new_password == data.current_password:
        raise HTTPException(422, "Choose a password different from the current one.")
    user.password_hash = hash_password(data.new_password)
    user.password_changed_at = datetime.now(timezone.utc)
    # Sign out every other session of this user.
    db.execute(update(UserSession).where(UserSession.user_id == user.id, UserSession.id != session.id,
                                         UserSession.revoked_at.is_(None))
               .values(revoked_at=datetime.now(timezone.utc)))
    log_event(db, category="security", action="Password changed", actor=actor_label(user), target=user.username,
              commit=False)
    db.commit()
    return Response(status_code=204)
