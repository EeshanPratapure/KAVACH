"""Resettable DEMO workspace (Phase 10).

The demo lives in its own folder, backend/demo-data/ (git-ignored): its own database, keys, packages and
evidence. Resetting it never touches backend/kavach.db or backend/keys/.

Run from the backend folder:
    python -m sample_data.demo --reset    # delete backend/demo-data/ and build a fresh demo dataset
    python -m sample_data.demo            # build it only if it doesn't exist yet

Then start the API on the demo data (PowerShell):
    $env:DATA_DIR = "demo-data"; uvicorn main:app --reload --port 8000

What the demo contains (all synthetic and labelled as such):
- 500 sample centre records (400 online, 100 offline) - generated, not real or connected sites
- 40 setters, 5 trustees, 3,000 synthetic questions whose statuses (~93% approved) were set by the
  seed script, not by a reviewer - enough approved questions to generate a valid 90-question paper
- demo accounts for every role, plus a second AIRLOCK custodian for the offline demo centre
Passwords: backend/demo-data/keys/demo-accounts.txt and centre-operators.txt (or DEMO_PASSWORD from .env
for the main demo accounts).
"""

import os
import shutil
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
DEMO_DIR = BACKEND / "demo-data"

# Point every data path at the demo folder BEFORE config is imported. Environment variables beat backend/.env,
# so even a DATABASE_URL in .env can't make this script touch the real database.
os.environ["DATA_DIR"] = str(DEMO_DIR)
for _name in ("DATABASE_URL", "DNA_KEY_FILE", "TRUSTEE_KEY_DIR", "PACKAGE_DIR", "PACKAGE_KEY_FILE",
              "DISTRIBUTION_KEY_FILE", "EVIDENCE_DIR", "EVIDENCE_KEY_FILE"):
    os.environ.pop(_name, None)

from config import settings  # noqa: E402


def _inside_demo(path: str) -> bool:
    try:
        Path(path).resolve().relative_to(DEMO_DIR)
        return True
    except ValueError:
        return False


def _check_paths() -> None:
    db_file = settings.database_url.removeprefix("sqlite:///")
    paths = [db_file, settings.dna_key_file, settings.trustee_key_dir, settings.package_dir,
             settings.package_key_file, settings.distribution_key_file, settings.evidence_dir,
             settings.evidence_key_file, str(settings.keys_dir)]
    outside = [p for p in paths if not _inside_demo(p)]
    if outside:
        sys.exit(f"Refusing to continue: these paths are outside {DEMO_DIR}: {outside}. "
                 "Remove them from backend/.env for the demo.")


def build() -> None:
    from sqlalchemy import select

    from database import SessionLocal
    from models import Centre, User
    from sample_data.accounts import OPERATORS_FILE, _append_operators_file, create_second_custodians
    from sample_data.seed import seed

    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    if not seed():
        print(f"The demo workspace already has data ({DEMO_DIR}). Use --reset to rebuild it.")
        return
    with SessionLocal() as db:
        # AIRLOCK needs two separately signed-in custodians at the offline demo centre.
        centre_id = db.scalar(select(User.centre_id).where(User.username == "centre.offline"))
        rows = create_second_custodians(db, [centre_id]) if centre_id else []
        if rows:
            _append_operators_file(rows)
        db.commit()
        offline_code = db.scalar(select(Centre.code).where(Centre.id == centre_id)) if centre_id else "-"
    print(f"Demo workspace ready: {DEMO_DIR}")
    print(f"  Demo accounts: {settings.keys_dir / 'demo-accounts.txt'}")
    print(f"  Second custodian for {offline_code}: {OPERATORS_FILE}")
    print('  Start the API on it:  $env:DATA_DIR = "demo-data"; uvicorn main:app --reload --port 8000')


def reset() -> None:
    if DEMO_DIR.exists():
        try:
            shutil.rmtree(DEMO_DIR)
        except PermissionError:
            sys.exit("Could not delete the demo folder: a file is in use. Stop the API server running on the "
                     "demo data first, then run this again.")
        print(f"Deleted the old demo workspace: {DEMO_DIR}")


if __name__ == "__main__":
    _check_paths()
    if "--reset" in sys.argv:
        reset()
    build()
