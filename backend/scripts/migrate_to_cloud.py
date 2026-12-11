"""Phase 12 - copy the local SQLite database (and its encrypted files) into PostgreSQL + private cloud storage.

    cd backend
    .\\.venv\\Scripts\\python.exe -m scripts.migrate_to_cloud --env-file .env.cloud            # migrate
    .\\.venv\\Scripts\\python.exe -m scripts.migrate_to_cloud --env-file .env.cloud --check    # verify only

`.env.cloud` (git-ignored) holds DATABASE_URL (Supabase Postgres), SUPABASE_URL and SUPABASE_SERVICE_KEY.
Your normal backend/.env is not touched, so local development keeps using SQLite.

What it does, in order — it stops at the first problem and never deletes anything:
 1. Backs up the source database (SQLite online-backup API) to backend/backups/ and checks the copy.
 2. Brings the target schema to the latest Alembic migration and refuses a target that already has data.
 3. Checks every value fits the PostgreSQL column (SQLite does not enforce VARCHAR lengths).
 4. Copies every table in foreign-key order inside ONE transaction (all or nothing), keeping every id.
 5. Moves each id sequence past the copied rows.
 6. Compares row counts and a SHA-256 of every row, table by table, between source and target.
 7. Runs KAVACH's own integrity checks on the cloud copy: audit hash chain, trustee signatures and paper
    hashes of every approval round, Paper DNA registry records, and the paper hash of every paper.
 8. Uploads sealed packages and encrypted evidence to the private bucket and reads each one back
    (byte-for-byte SHA-256 match; evidence is also decrypted and checked against its recorded hash).
The source database and local files are only ever read.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def load_env(env_file: Path) -> None:
    """Load the cloud settings BEFORE config.settings is imported (it reads the environment once)."""
    from dotenv import dotenv_values

    if not env_file.is_file():
        sys.exit(f"Missing {env_file}. Create it from .env.cloud.example first.")
    values = {k: v for k, v in dotenv_values(env_file).items() if v is not None}
    for required in ("DATABASE_URL", "SUPABASE_URL", "SUPABASE_SERVICE_KEY"):
        if not values.get(required):
            sys.exit(f"{env_file.name} must set {required}.")
    os.environ.update(values)
    os.environ["STORAGE_BACKEND"] = "supabase"
    os.environ["ENVIRONMENT"] = "development"  # this is a local tool; production checks are for the API
    os.environ["ALLOW_KEY_CREATION"] = "false"  # verifying must never create a key
    os.environ["TRUSTLINE_WORKER_SECONDS"] = "0"
    for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TRUSTLINE_NUMBERS"):
        os.environ[k] = ""  # never send WhatsApp messages from a migration


def say(msg: str) -> None:
    print(msg, flush=True)


# ---------- 1. backup ----------

def backup(source: Path) -> Path:
    folder = BACKEND / "backups"
    folder.mkdir(exist_ok=True)
    dest = folder / f"{source.stem}-{datetime.now():%Y%m%d-%H%M%S}.db"
    src = sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True)
    dst = sqlite3.connect(dest)
    with dst:
        src.backup(dst)  # consistent snapshot even while the local API is running
    ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
    src.close()
    dst.close()
    if ok != "ok":
        sys.exit(f"Backup integrity check failed: {ok}")
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    say(f"  backup: {dest.relative_to(BACKEND)}  sha256={digest[:16]}...  integrity=ok")
    return dest


# ---------- row normalisation (for checksums) ----------

def norm(value):
    if isinstance(value, datetime):
        value = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).hex()
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return value


def table_digest(conn, table) -> tuple[int, str]:
    from sqlalchemy import select

    pk = list(table.primary_key.columns)
    h = hashlib.sha256()
    n = 0
    for row in conn.execute(select(table).order_by(*pk)).mappings():
        h.update(json.dumps([norm(row[c.name]) for c in table.columns], default=str).encode())
        n += 1
    return n, h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env-file", default=".env.cloud", help="file with the cloud settings (git-ignored)")
    ap.add_argument("--source", default="kavach.db", help="local SQLite database (read only)")
    ap.add_argument("--check", action="store_true", help="copy no rows: compare source and target, run the integrity checks, upload any missing files")
    ap.add_argument("--skip-files", action="store_true", help="do not upload packages/evidence")
    args = ap.parse_args()

    load_env((BACKEND / args.env_file) if not Path(args.env_file).is_absolute() else Path(args.env_file))
    source = (BACKEND / args.source).resolve()
    if not source.is_file():
        sys.exit(f"Source database not found: {source}")

    sys.path.insert(0, str(BACKEND))
    from sqlalchemy import String, create_engine, func, select, text

    import models  # noqa: F401
    from config import settings
    from database import Base, SessionLocal, engine, init_db

    if settings.is_sqlite:
        sys.exit("DATABASE_URL in the env file must be PostgreSQL.")
    say(f"KAVACH cloud migration - source {source.name} -> PostgreSQL "
        f"(schema {settings.db_schema or 'public'}) + private bucket {settings.storage_bucket}")

    src_engine = create_engine(f"sqlite:///file:{source.as_posix()}?mode=ro&uri=true")
    tables = Base.metadata.sorted_tables  # parents before children (no foreign-key cycles)

    # Every source table must be known to the models (nothing silently left behind).
    with src_engine.connect() as s:
        src_tables = {r[0] for r in s.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    unknown = src_tables - {t.name for t in tables}
    if unknown:
        sys.exit(f"Source has tables the models do not define: {sorted(unknown)} - stopping.")

    if not args.check:
        say("1. Backing up the source database")
        backup(source)

        say("2. Preparing the target schema (Alembic)")
        init_db()
        with engine.connect() as t:
            busy = {tb.name: n for tb in tables if (n := t.execute(select(func.count()).select_from(tb)).scalar())}
        if busy:
            sys.exit(f"The target already has data ({busy}). Migrate only into an empty database - stopping.")

        say("3. Checking values fit the PostgreSQL columns")
        too_long = []
        with src_engine.connect() as s:
            for tb in tables:
                for col in tb.columns:
                    if isinstance(col.type, String) and col.type.length:
                        n = s.execute(select(func.count()).select_from(tb)
                                      .where(func.length(col) > col.type.length)).scalar()
                        if n:
                            too_long.append(f"{tb.name}.{col.name} ({n} rows > {col.type.length})")
        if too_long:
            sys.exit("Values longer than their column allows: " + ", ".join(too_long) + " - stopping.")

        say("4. Copying every table in one transaction")
        with src_engine.connect() as s, engine.begin() as t:
            for tb in tables:
                rows = [dict(r) for r in s.execute(select(tb)).mappings()]
                for i in range(0, len(rows), 500):
                    t.execute(tb.insert(), rows[i:i + 500])
                say(f"   {tb.name:28} {len(rows):>6}")

            say("5. Moving id sequences past the copied rows")
            for tb in tables:
                pk = list(tb.primary_key.columns)
                if len(pk) == 1 and pk[0].autoincrement in (True, "auto") and pk[0].type.python_type is int:
                    t.execute(text(
                        f"SELECT setval(pg_get_serial_sequence(:t, :c), COALESCE(MAX(\"{pk[0].name}\"), 1), "
                        f"MAX(\"{pk[0].name}\") IS NOT NULL) FROM \"{tb.name}\""), {"t": tb.name, "c": pk[0].name})

    say("6. Comparing row counts and row checksums")
    mismatched = []
    total = 0
    with src_engine.connect() as s, engine.connect() as t:
        for tb in tables:
            a, b = table_digest(s, tb), table_digest(t, tb)
            total += a[0]
            flag = "ok" if a == b else "MISMATCH"
            if a != b:
                mismatched.append(tb.name)
            say(f"   {tb.name:28} source {a[0]:>6}  cloud {b[0]:>6}  {flag}")
    if mismatched:
        sys.exit(f"Source and cloud differ in: {mismatched} - investigate before using the cloud copy.")
    say(f"   all {len(tables)} tables identical ({total} rows)")

    say("7. KAVACH integrity checks on the cloud copy")
    from models import ApprovalRound, DnaPaperRecord, EvidenceFile, Exam, Investigation, Paper
    from services import approvals, forensics
    from services import paper_generator as gen
    from services.audit import verify_chain

    problems = []
    with SessionLocal() as db:
        chain = verify_chain(db)
        say(f"   audit chain: {'intact' if chain['intact'] else 'BROKEN'} ({chain['checked']} entries)")
        if not chain["intact"]:
            problems.append(f"audit chain broken at id {chain['broken_at_id']}")
        for paper in db.scalars(select(Paper)):
            exam = db.get(Exam, paper.exam_id)
            ok = paper.sha256 is None or gen.paper_hash(paper, exam) == paper.sha256
            say(f"   paper {paper.code}: hash {'matches' if ok else 'DIFFERS'}")
            if not ok:
                problems.append(f"paper {paper.code} hash differs")
        for rnd in db.scalars(select(ApprovalRound)):
            paper = db.get(Paper, rnd.paper_id)
            v = approvals.verify_round(db, rnd, paper, db.get(Exam, paper.exam_id))
            ok = v["paper_ok"] and v["package_ok"] and v["all_signatures_valid"]
            say(f"   round {rnd.code}: {len(v['decisions'])} signed decisions, "
                f"{v['valid_approvals']}/{v['required']} valid approvals, {'verified' if ok else 'FAILED'}")
            if not ok:
                problems.append(f"approval round {rnd.code} does not verify")
        for rec in db.scalars(select(DnaPaperRecord)):
            v = forensics.verify_record(rec)
            say(f"   Paper DNA record {rec.paper_code if hasattr(rec, 'paper_code') else rec.id}: "
                f"{'verified' if v['ok'] else 'FAILED'} ({v['variants_checked']} variants)")
            if not v["ok"]:
                problems.append(f"Paper DNA record {rec.id} does not verify")
    if problems:
        sys.exit("Integrity checks failed: " + "; ".join(problems))

    if args.skip_files:
        say("8. Files skipped (--skip-files)")
    else:
        say("8. Uploading encrypted files to the private bucket and reading them back")
        from models import CentrePackage
        from services import storage

        storage.ensure_private_bucket()
        # Read the file list, then release the database connection: uploads can take minutes and the pooler
        # closes idle connections.
        with SessionLocal() as db:
            items = [("packages", p.file_name, Path(settings.package_dir) / p.file_name)
                     for p in db.scalars(select(CentrePackage))]
            items += [("evidence", e.stored_name, Path(settings.evidence_dir) / e.stored_name)
                      for e in db.scalars(select(EvidenceFile))]

        def sync_one(area: str, name: str, local: bytes) -> bool:
            """Upload if missing, then read back; retried on network errors. True = bucket copy matches."""
            for attempt in range(1, 6):
                try:
                    remote = storage.get(area, name)
                    if remote is None:
                        try:
                            storage.put(area, name, local)
                        except storage.StorageError:
                            pass  # e.g. stored by an attempt whose answer was lost; the read-back decides
                        remote = storage.get(area, name)
                        if remote is None:
                            raise storage.StorageError("not in the bucket after upload")
                    return hashlib.sha256(remote).digest() == hashlib.sha256(local).digest()
                except storage.StorageError as exc:
                    if attempt == 5:
                        raise
                    say(f"   retrying {area}/{name} after: {exc}")
                    time.sleep(2 * attempt)
            return False

        moved = 0
        for i, (area, name, path) in enumerate(items, 1):
            if not path.is_file():
                problems.append(f"{area}/{name} missing locally")
                continue
            if sync_one(area, name, path.read_bytes()):
                moved += 1
            else:
                problems.append(f"{area}/{name} differs after upload")
            if i % 50 == 0 or i == len(items):
                say(f"   {i}/{len(items)} checked")
        with SessionLocal() as db:
            for ev in db.scalars(select(EvidenceFile)):
                inv = db.get(Investigation, ev.investigation_id)
                forensics.read_evidence(inv.code, ev)  # decrypts and checks the recorded SHA-256
        say(f"   {moved} of {len(items)} files present in the bucket with matching SHA-256; "
            "evidence decrypts and matches its recorded hash")
        if problems:
            sys.exit("File migration problems: " + "; ".join(problems))

    say("Done. The source database and local files were only read; your local setup is unchanged.")


if __name__ == "__main__":
    main()
