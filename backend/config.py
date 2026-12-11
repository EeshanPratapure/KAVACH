"""Application settings, loaded from environment variables / backend/.env."""

from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    app_name: str = "KAVACH API"
    app_version: str = "0.1.0"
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
