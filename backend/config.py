"""Application settings, loaded from environment variables / backend/.env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    app_name: str = "KAVACH API"
    app_version: str = "0.1.0"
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

    # Twilio WhatsApp Sandbox (Phase 6). Leave empty to use simulation mode.
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_from: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
