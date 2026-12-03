"""Application configuration loaded from environment variables (and ``backend/.env``)."""

from __future__ import annotations

import logging
import secrets
from functools import lru_cache
from typing import Annotated
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent

log = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Kairos"
    environment: str = Field(default="development", pattern="^(development|test|production)$")
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    timezone: str = "Asia/Kolkata"

    database_url: str = f"sqlite:///{(BACKEND_ROOT / 'kairos.db').as_posix()}"
    database_echo: bool = False

    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 7
    cookie_secure: bool = False
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Self-registration as faculty requires this institution-issued code; empty disables it.
    faculty_invite_code: str = ""

    model_dir: Path = PROJECT_ROOT / "ml" / "models"
    model_version: str = ""  # empty = the DB-active version, else the most recently trained

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "Kairos <no-reply@kairos.local>"

    # Development seed accounts share this password (see README "Demo accounts").
    seed_demo_password: str = ""

    # College ERP integration (SIS + Assignment Portal). When both are set, academic records come from the
    # college automatically and students/faculty link their accounts by PRN / staff ID instead of typing data.
    college_api_url: str = ""  # e.g. http://localhost:8100/api/v1
    college_api_key: str = ""
    college_webhook_secret: str = ""  # verifies "changes available" webhooks from the college
    college_sync_interval_seconds: int = 60  # change-feed poll interval; 0 disables the background poller
    college_timeout_seconds: float = 10.0

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value):
        if isinstance(value, str) and not value.startswith("["):
            return [v.strip() for v in value.split(",") if v.strip()]
        return value

    @field_validator("model_dir", mode="after")
    @classmethod
    def _resolve_model_dir(cls, value: Path) -> Path:
        return value if value.is_absolute() else (BACKEND_ROOT / value).resolve()

    @field_validator("database_url", mode="after")
    @classmethod
    def _resolve_sqlite_path(cls, value: str) -> str:
        prefix = "sqlite:///"
        if value.startswith(prefix) and not value.startswith(prefix + "/") and ":memory:" not in value:
            relative = value[len(prefix):]
            if not Path(relative).is_absolute():
                return prefix + (BACKEND_ROOT / relative).resolve().as_posix()
        return value

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def college_enabled(self) -> bool:
        return bool(self.college_api_url and self.college_api_key)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.jwt_secret:
        if settings.environment == "production":
            raise RuntimeError("JWT_SECRET must be set in production")
        # Development convenience only: sessions will not survive a restart.
        settings.jwt_secret = secrets.token_urlsafe(48)
        log.warning("JWT_SECRET not set; using an ephemeral secret (set it in backend/.env)")
    return settings
