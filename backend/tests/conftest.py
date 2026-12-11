"""Test setup: every test session uses a fresh temporary SQLite database, never kavach.db,
Gemini is unconfigured unless a test patches it, and the demo accounts share a test-only password
(the generated accounts file, the Paper DNA key, trustee signing keys, centre packages and their
keys go to a temp folder, not backend/keys) and Twilio is never configured."""

import os
import sys
import tempfile
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp(prefix="kavach-test-"))
# Phase 12: KAVACH_TEST_DATABASE_URL runs the same suite against PostgreSQL, inside a throwaway schema
# (dropped and recreated at the start of every run; "public" is refused). Default: a temp SQLite file.
_PG_URL = os.environ.get("KAVACH_TEST_DATABASE_URL", "")
_PG_SCHEMA = os.environ.get("KAVACH_TEST_DB_SCHEMA", "kavach_test")
if _PG_URL:
    assert _PG_SCHEMA != "public", "Tests never run in the public schema."
    os.environ["DATABASE_URL"] = _PG_URL
    os.environ["DB_SCHEMA"] = _PG_SCHEMA
else:
    os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
    os.environ["DB_SCHEMA"] = ""
os.environ["ENVIRONMENT"] = "development"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["GEMINI_API_KEY"] = ""
os.environ["DNA_KEY_FILE"] = str(_tmp / "paper-dna.key")
os.environ["TRUSTEE_KEY_DIR"] = str(_tmp / "trustee-keys")
# Phase 7: sealed packages and their keys also go to the temp folder.
os.environ["PACKAGE_DIR"] = str(_tmp / "packages")
os.environ["PACKAGE_KEY_FILE"] = str(_tmp / "package-master.key")
os.environ["DISTRIBUTION_KEY_FILE"] = str(_tmp / "distribution.ed25519")
# Phase 9: encrypted leak evidence and its key.
os.environ["EVIDENCE_DIR"] = str(_tmp / "evidence")
os.environ["EVIDENCE_KEY_FILE"] = str(_tmp / "evidence.key")
# Never send real WhatsApp messages from tests.
for _k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_WHATSAPP_FROM", "TRUSTLINE_NUMBERS",
           "TRUSTLINE_PUBLIC_URL", "TWILIO_TRUSTEE_NUMBERS", "TWILIO_CONTROLLER_NUMBER"):
    os.environ[_k] = ""
os.environ["TRUSTLINE_PROVIDER"] = "auto"
os.environ["TRUSTLINE_WORKER_SECONDS"] = "0"  # TRUSTLINE tests drive retries and reminders directly
os.environ["DEMO_PASSWORD"] = TEST_PASSWORD = "test-only-password-1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

import sample_data.accounts as accounts  # noqa: E402

accounts.ACCOUNTS_FILE = _tmp / "demo-accounts.txt"
accounts.OPERATORS_FILE = _tmp / "centre-operators.txt"

if _PG_URL:
    from database import engine as _engine  # noqa: E402

    with _engine.begin() as _conn:  # a fresh, empty schema for this run
        _conn.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{_PG_SCHEMA}" CASCADE')
        _conn.exec_driver_sql(f'CREATE SCHEMA "{_PG_SCHEMA}"')

from main import app  # noqa: E402

_tokens: dict[str, str] = {}


def token_for(username: str) -> str:
    """Sign in through the real endpoint (separate client, so no cookies leak between roles)."""
    if username not in _tokens:
        r = TestClient(app).post("/api/auth/login", json={"username": username, "password": TEST_PASSWORD})
        assert r.status_code == 200, r.text
        _tokens[username] = r.cookies["kavach_session"]
    return _tokens[username]


@pytest.fixture(scope="session")
def app_client():
    with TestClient(app) as c:  # runs the lifespan, which seeds sample data and demo accounts
        yield c


@pytest.fixture(scope="session")
def client(app_client):
    """Signed in as the Exam Controller (session cookie)."""
    app_client.cookies.set("kavach_session", token_for("controller"))
    return app_client


@pytest.fixture(scope="session")
def auth(app_client):
    """auth("setter01") -> headers that act as that user for one request."""
    return lambda username: {"Authorization": f"Bearer {token_for(username)}"}


@pytest.fixture
def anon(app_client):
    """A client with no session at all."""
    return TestClient(app)
