"""Application settings, loaded from environment variables / backend/.env."""

from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    app_name: str = "KAVACH API"
    app_version: str = "0.1.0"
    # "development" (default, local) or "production" (cloud). Production refuses insecure settings at
    # startup: SQLite, local file storage, non-Secure cookies, missing allowed origins and key auto-creation.
    environment: str = "development"
    # Optional separate data folder (Phase 10). When set, the database, keys, packages and evidence all live
    # inside it instead of backend/ — used by the resettable demo workspace (python -m sample_data.demo).
    # Any path set explicitly below still wins.
    data_dir: str = ""
    database_url: str = f"sqlite:///{(BASE_DIR / 'kavach.db').as_posix()}"
    # Comma-separated list of allowed frontend origins.
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Google Gemini (Phase 3) — question generation. Leave the key empty to disable AI generation.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash"
    gemini_timeout_seconds: int = 90

    # OCR uploads (Phase 3).
    upload_max_mb: int = 10
    upload_max_pdf_pages: int = 10

    # Sign-in (Phase 4).
    session_hours: int = 8
    # Cookie "Secure" flag. Keep False for http://localhost; set True behind HTTPS.
    session_cookie_secure: bool = False
    # Optional: one password for every demo account (min. 10 characters). If empty, a random
    # password is generated per account and written to backend/keys/demo-accounts.txt (git-ignored).
    demo_password: str = ""

    # Paper DNA (Phase 5): AES-256 key that encrypts each centre variant's question/option mapping.
    # Created automatically on first use. Git-ignored — back it up: without it mappings can't be read.
    dna_key_file: str = str(BASE_DIR / "keys" / "paper-dna.key")

    # Trustee approval (Phase 6): one Ed25519 signing key per trustee, created on first use.
    # Git-ignored. The matching public keys are stored in the database.
    trustee_key_dir: str = str(BASE_DIR / "keys" / "trustees")
    # How long a trustee's one-time review token stays valid.
    review_challenge_minutes: int = 30
    # Link included in notifications (the portal, where all decisions happen).
    app_url: str = "http://localhost:3000"

    # Centre distribution (Phase 7). Encrypted package files (git-ignored folder), the AES-256 master
    # key that wraps each package's data key, and the Ed25519 key that signs package manifests.
    # Keys are created on first use and must be backed up.
    package_dir: str = str(BASE_DIR / "packages")
    package_key_file: str = str(BASE_DIR / "keys" / "package-master.key")
    distribution_key_file: str = str(BASE_DIR / "keys" / "distribution.ed25519")
    # AIRLOCK (Phase 8): the release window written into each authorization capsule —
    # from this many minutes before the exam start until the end of the exam plus the grace period.
    airlock_release_lead_minutes: int = 30
    airlock_release_grace_minutes: int = 30
    # Leak investigation (Phase 9): uploaded evidence is stored AES-256-GCM encrypted in this git-ignored
    # folder, under a key created on first use. Limits for evidence uploads (PDF/PNG/JPG).
    evidence_dir: str = str(BASE_DIR / "evidence")
    evidence_key_file: str = str(BASE_DIR / "keys" / "evidence.key")
    evidence_max_mb: int = 20
    evidence_max_pdf_pages: int = 30

    # Twilio WhatsApp Sandbox (Phase 6). Leave empty to use the labelled simulation mode.
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_from: str = ""  # e.g. whatsapp:+14155238886 (the sandbox number)
    # Recipients who joined the sandbox: "T-1=+9198xxxxxxxx,T-2=+9199xxxxxxxx".
    twilio_trustee_numbers: str = ""
    twilio_controller_number: str = ""  # e.g. +9198xxxxxxxx

    # KAVACH TRUSTLINE (Phase 11). Provider: auto (Twilio when configured, else mock) | twilio | mock | meta
    # ("meta" is an interface stub in this prototype and falls back to the mock provider).
    trustline_provider: str = "auto"
    # Any account's WhatsApp number by username: "setter01=+9198xxxxxxxx,centre.online=+9199xxxxxxxx".
    # Also used to recognise who sent an inbound command. Trustees/controller may use the Phase 6 settings.
    trustline_numbers: str = ""
    # Public https address of this API that Twilio can reach (e.g. an ngrok tunnel). Needed for delivery
    # receipts and for checking webhook signatures against the exact URL Twilio called.
    trustline_public_url: str = ""
    trustline_worker_seconds: int = 60  # retry + reminder loop; 0 turns it off
    trustline_max_attempts: int = 3
    trustline_reminder_hours: int = 12  # remind trustees who have not decided after this long

    # Phase 12 — cloud deployment.
    # Where sealed packages and encrypted evidence are kept: "local" (folders above) or "supabase" (a PRIVATE
    # Supabase Storage bucket; the service key stays on the backend and is never sent to the browser).
    storage_backend: str = "local"
    supabase_url: str = ""  # e.g. https://<project-ref>.supabase.co
    supabase_service_key: str = ""  # secret / service_role key — backend only
    storage_bucket: str = "kavach-private"
    # Create missing key files on first use. Defaults to on locally and OFF in production.
    allow_key_creation: bool | None = None
    # PostgreSQL connection pool (ignored for SQLite).
    db_pool_size: int = 5
    db_max_overflow: int = 5
    # Optional PostgreSQL schema (tests and migration rehearsals use a throwaway one). Empty = "public".
    db_schema: str = ""

    @model_validator(mode="after")
    def _use_data_dir(self) -> "Settings":
        if not self.data_dir:
            return self
        root = Path(self.data_dir).resolve()
        defaults = {
            "database_url": f"sqlite:///{(root / 'kavach.db').as_posix()}",
            "dna_key_file": str(root / "keys" / "paper-dna.key"),
            "trustee_key_dir": str(root / "keys" / "trustees"),
            "package_dir": str(root / "packages"),
            "package_key_file": str(root / "keys" / "package-master.key"),
            "distribution_key_file": str(root / "keys" / "distribution.ed25519"),
            "evidence_dir": str(root / "evidence"),
            "evidence_key_file": str(root / "keys" / "evidence.key"),
        }
        for name, value in defaults.items():
            if name not in self.model_fields_set:
                setattr(self, name, value)
        return self

    @model_validator(mode="after")
    def _normalise_database_url(self) -> "Settings":
        """Accept the postgres:// / postgresql:// URLs that Supabase and Render show, and use psycopg 3."""
        url = self.database_url.strip()
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                url = "postgresql+psycopg://" + url[len(prefix):]
        if url.startswith("postgresql+psycopg://") and "sslmode=" not in url:
            host = url.split("@")[-1].split("/")[0].split(":")[0]
            if host not in ("localhost", "127.0.0.1", "::1"):
                url += ("&" if "?" in url else "?") + "sslmode=require"  # encrypted connection to the cloud
        self.database_url = url
        import re
        if self.db_schema and not re.fullmatch(r"[a-z_][a-z0-9_]{0,40}", self.db_schema):
            raise ValueError("DB_SCHEMA must be a simple lower-case identifier.")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() == "production"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def key_creation_allowed(self) -> bool:
        return (not self.is_production) if self.allow_key_creation is None else self.allow_key_creation

    def production_problems(self) -> list[str]:
        """Settings that would make a production deployment unsafe or lose data on redeploy."""
        if not self.is_production:
            return []
        problems = []
        if self.is_sqlite:
            problems.append("DATABASE_URL must point to PostgreSQL (SQLite lives on the temporary disk).")
        if self.storage_backend.strip().lower() != "supabase":
            problems.append("STORAGE_BACKEND must be 'supabase' (local files are wiped on redeploy).")
        elif not (self.supabase_url and self.supabase_service_key):
            problems.append("SUPABASE_URL and SUPABASE_SERVICE_KEY are required for cloud storage.")
        if not self.session_cookie_secure:
            problems.append("SESSION_COOKIE_SECURE must be true (HTTPS only).")
        if not self.cors_origin_list or any("localhost" in o or "127.0.0.1" in o for o in self.cors_origin_list):
            problems.append("CORS_ORIGINS must list only the deployed frontend origin(s).")
        if self.key_creation_allowed:
            problems.append("ALLOW_KEY_CREATION must be off in production (restore keys from backup instead).")
        if self.demo_password:
            problems.append("DEMO_PASSWORD must not be set in production.")
        return problems

    @property
    def keys_dir(self) -> Path:
        """Folder for git-ignored key and password files."""
        return (Path(self.data_dir).resolve() if self.data_dir else BASE_DIR) / "keys"

    @property
    def twilio_configured(self) -> bool:
        return bool(self.twilio_account_sid and self.twilio_auth_token and self.twilio_whatsapp_from)

    @property
    def trustee_number_map(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for part in self.twilio_trustee_numbers.split(","):
            if "=" in part:
                code, number = part.split("=", 1)
                if code.strip() and number.strip():
                    out[code.strip().upper()] = number.strip()
        return out

    @property
    def trustline_number_map(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for part in self.trustline_numbers.split(","):
            if "=" in part:
                name, number = part.split("=", 1)
                if name.strip() and number.strip():
                    out[name.strip().lower()] = number.strip()
        return out

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
