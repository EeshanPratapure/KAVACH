"""Roles, permissions and DEMO accounts (Phase 4).

`sync_roles` runs on every start so the database always matches utils/roles.py.
`seed_accounts` creates demo users once (when the users table is empty). Passwords are never
hard-coded: they come from DEMO_PASSWORD in backend/.env, or are generated randomly and written
to backend/keys/demo-accounts.txt (git-ignored).

Regenerate every demo password (old sessions are revoked):
    python -m sample_data.accounts --reset-passwords

Create one Centre Operator account for every centre that has none (Phase 7). Usernames are
"op.<centre id>" (e.g. op.kv-del-002); each gets a random password written to
backend/keys/centre-operators.txt (git-ignored). Existing accounts and passwords are not touched:
    python -m sample_data.accounts --centre-operators

AIRLOCK (Phase 8) needs two custodians at every offline centre. Create a second operator
("op2.<centre id>") for each offline centre that has only one, same password file:
    python -m sample_data.accounts --airlock-custodians
"""

import sys
from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from config import BASE_DIR, settings
from database import SessionLocal, init_db
from models import Centre, Permission, Role, Setter, Trustee, User, UserSession
from services.audit import log_event
from utils.passwords import MIN_LENGTH, generate_password, hash_password
from utils.roles import HOME_PATH, PERMISSIONS, ROLES

ACCOUNTS_FILE = BASE_DIR / "keys" / "demo-accounts.txt"
OPERATORS_FILE = BASE_DIR / "keys" / "centre-operators.txt"


def sync_roles(db: Session) -> None:
    perms = {p.code: p for p in db.scalars(select(Permission))}
    for code, desc in PERMISSIONS.items():
        if code not in perms:
            perms[code] = Permission(code=code, description=desc)
            db.add(perms[code])
        else:
            perms[code].description = desc
    for code in set(perms) - set(PERMISSIONS):
        db.delete(perms.pop(code))
    db.flush()
    roles = {r.code: r for r in db.scalars(select(Role))}
    for code, spec in ROLES.items():
        role = roles.get(code) or Role(code=code)
        role.name, role.description = spec["name"], spec["description"]
        role.permissions = [perms[p] for p in spec["permissions"]]
        db.add(role)
    db.flush()


def _demo_users(db: Session) -> list[dict]:
    """(username, full name, role, links) for every demo account."""
    users = [
        {"username": "admin", "full_name": "Platform Administrator", "role": "SUPER_ADMIN"},
        {"username": "controller", "full_name": "Exam Controller", "role": "EXAM_CONTROLLER"},
        {"username": "auditor", "full_name": "Audit Officer", "role": "AUDIT_OFFICER"},
    ]
    for s in db.scalars(select(Setter).order_by(Setter.id)):
        num = s.code.split("-")[-1]
        users.append({"username": f"setter{num}", "full_name": s.name, "email": s.email,
                      "role": "QUESTION_SETTER", "setter_id": s.id})
    for t in db.scalars(select(Trustee).order_by(Trustee.id)):
        users.append({"username": f"trustee{t.code.split('-')[-1]}", "full_name": t.name, "email": t.email,
                      "role": "TRUSTEE", "trustee_id": t.id})
    for mode in ("online", "offline"):
        c = db.scalar(select(Centre).where(Centre.mode == mode).order_by(Centre.id).limit(1))
        if c:
            users.append({"username": f"centre.{mode}", "full_name": f"Operator · {c.code}",
                          "role": "CENTRE_OPERATOR", "centre_id": c.id})
    return users


def _password_for_all() -> str | None:
    pw = settings.demo_password.strip()
    if not pw:
        return None
    if len(pw) < MIN_LENGTH:
        raise SystemExit(f"DEMO_PASSWORD must be at least {MIN_LENGTH} characters.")
    return pw


def _write_accounts_file(rows: list[tuple[str, str, str]]) -> None:
    ACCOUNTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "KAVACH demo accounts — LOCAL ONLY. This file is git-ignored; never commit or share it.",
        f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}. "
        "Regenerate: python -m sample_data.accounts --reset-passwords",
        "",
        f"{'USERNAME':<18}{'ROLE':<18}PASSWORD",
    ]
    lines += [f"{u:<18}{r:<18}{p}" for u, r, p in rows]
    ACCOUNTS_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def seed_accounts(db: Session) -> int:
    """Create demo accounts if there are none. Returns how many were created."""
    sync_roles(db)
    if db.scalar(select(func.count(User.id))):
        return 0
    roles = {r.code: r for r in db.scalars(select(Role))}
    shared = _password_for_all()
    rows = []
    for spec in _demo_users(db):
        password = shared or generate_password()
        db.add(User(
            username=spec["username"], full_name=spec["full_name"], email=spec.get("email", ""),
            password_hash=hash_password(password), role_id=roles[spec["role"]].id,
            setter_id=spec.get("setter_id"), trustee_id=spec.get("trustee_id"), centre_id=spec.get("centre_id"),
        ))
        rows.append((spec["username"], spec["role"], "(DEMO_PASSWORD from .env)" if shared else password))
    db.flush()
    _write_accounts_file(rows)
    log_event(db, category="security", action="Demo accounts created", actor="system",
              target=f"{len(rows)} accounts",
              details={"roles": {code: sum(1 for r in rows if r[1] == code) for code in ROLES},
                       "password_source": "DEMO_PASSWORD" if shared else "random, keys/demo-accounts.txt"},
              commit=False)
    print(f"KAVACH: created {len(rows)} demo accounts — sign-in details in {ACCOUNTS_FILE}")
    return len(rows)


def reset_passwords() -> None:
    init_db()
    with SessionLocal() as db:
        sync_roles(db)
        shared = _password_for_all()
        rows = []
        for user in db.scalars(select(User).order_by(User.id)):
            password = shared or generate_password()
            user.password_hash = hash_password(password)
            user.password_changed_at = datetime.now(timezone.utc)
            rows.append((user.username, user.role.code, "(DEMO_PASSWORD from .env)" if shared else password))
        db.execute(update(UserSession).where(UserSession.revoked_at.is_(None))
                   .values(revoked_at=datetime.now(timezone.utc)))
        _write_accounts_file(rows)
        log_event(db, category="security", action="Demo passwords reset", actor="system (command line)",
                  target=f"{len(rows)} accounts", severity="warning", commit=False)
        db.commit()
    print(f"Reset {len(rows)} passwords. Details: {ACCOUNTS_FILE}")


def create_centre_operators(db: Session, centre_ids: list[int] | None = None) -> list[tuple[str, str, str]]:
    """One CENTRE_OPERATOR account per centre without an active operator. Each account is linked to
    exactly one centre, which is all the backend lets it see. Returns (username, centre, password)."""
    sync_roles(db)
    role = db.scalar(select(Role).where(Role.code == "CENTRE_OPERATOR"))
    staffed = set(db.scalars(select(User.centre_id).where(User.centre_id.is_not(None))))
    query = select(Centre).order_by(Centre.mode.desc(), Centre.code)
    if centre_ids is not None:
        query = query.where(Centre.id.in_(centre_ids))
    rows = []
    for c in db.scalars(query):
        if c.id in staffed:
            continue
        username = f"op.{c.code.lower()}"
        if db.scalar(select(User.id).where(User.username == username)):
            continue
        password = generate_password()
        db.add(User(username=username, full_name=f"Operator · {c.code}", email="", role_id=role.id,
                    password_hash=hash_password(password), centre_id=c.id))
        rows.append((username, c.code, password))
    db.flush()
    if rows:
        log_event(db, category="security", action="Centre operator accounts created", actor="system (command line)",
                  target=f"{len(rows)} accounts", details={"centres": len(rows), "password_source": "random"},
                  commit=False)
    return rows


def create_second_custodians(db: Session, centre_ids: list[int] | None = None) -> list[tuple[str, str, str]]:
    """A second CENTRE_OPERATOR for each offline centre that has fewer than two, so AIRLOCK dual custody
    has two separately authenticated people. Returns (username, centre, password)."""
    sync_roles(db)
    role = db.scalar(select(Role).where(Role.code == "CENTRE_OPERATOR"))
    query = select(Centre).where(Centre.mode == "offline").order_by(Centre.code)
    if centre_ids is not None:
        query = query.where(Centre.id.in_(centre_ids))
    rows = []
    for c in db.scalars(query):
        staff = db.scalar(select(func.count()).select_from(User).where(User.centre_id == c.id, User.role_id == role.id,
                                                                       User.is_active.is_(True)))
        username = f"op2.{c.code.lower()}"
        if staff >= 2 or db.scalar(select(User.id).where(User.username == username)):
            continue
        password = generate_password()
        db.add(User(username=username, full_name=f"Second custodian · {c.code}", email="", role_id=role.id,
                    password_hash=hash_password(password), centre_id=c.id))
        rows.append((username, c.code, password))
    db.flush()
    if rows:
        log_event(db, category="security", action="AIRLOCK custodian accounts created", actor="system (command line)",
                  target=f"{len(rows)} accounts", details={"centres": len(rows), "password_source": "random"},
                  commit=False)
    return rows


def _append_operators_file(rows: list[tuple[str, str, str]]) -> None:
    OPERATORS_FILE.parent.mkdir(parents=True, exist_ok=True)
    new = not OPERATORS_FILE.exists()
    with open(OPERATORS_FILE, "a", encoding="utf-8") as f:
        if new:
            f.write("KAVACH centre operator accounts — LOCAL ONLY. Git-ignored; never commit or share it.\n"
                    f"{'USERNAME':<20}{'CENTRE':<14}PASSWORD\n")
        f.write(f"# added {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}\n")
        f.writelines(f"{u:<20}{c:<14}{p}\n" for u, c, p in rows)


def centre_operators_command() -> None:
    init_db()
    with SessionLocal() as db:
        rows = create_centre_operators(db)
        if rows:
            _append_operators_file(rows)  # passwords are saved before the accounts are committed
        db.commit()
    print(f"Created {len(rows)} centre operator accounts." + (f" Passwords: {OPERATORS_FILE}" if rows else ""))


def airlock_custodians_command() -> None:
    init_db()
    with SessionLocal() as db:
        rows = create_second_custodians(db)
        if rows:
            _append_operators_file(rows)
        db.commit()
    print(f"Created {len(rows)} second-custodian accounts." + (f" Passwords: {OPERATORS_FILE}" if rows else ""))


__all__ = ["seed_accounts", "sync_roles", "reset_passwords", "create_centre_operators", "create_second_custodians",
           "HOME_PATH"]

if __name__ == "__main__":
    if "--reset-passwords" in sys.argv:
        reset_passwords()
    elif "--centre-operators" in sys.argv:
        centre_operators_command()
    elif "--airlock-custodians" in sys.argv:
        airlock_custodians_command()
    else:
        print(__doc__)
