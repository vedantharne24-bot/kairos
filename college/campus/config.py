"""Configuration (environment variables with the ``CAMPUS_`` prefix, or ``college/.env``)."""

from __future__ import annotations

import logging
import secrets
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

COLLEGE_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = Path(__file__).resolve().parent

log = logging.getLogger("campus")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CAMPUS_", env_file=COLLEGE_ROOT / ".env",
                                      env_file_encoding="utf-8", extra="ignore")

    environment: str = Field(default="development", pattern="^(development|test|production)$")
    institution_code: str = "DIE-PUNE"
    institution_name: str = "Demo Institute of Engineering"
    institution_city: str = "Pune"
    timezone: str = "Asia/Kolkata"
    database_url: str = f"sqlite:///{(COLLEGE_ROOT / 'campus.db').as_posix()}"
    secret_key: str = ""
    public_url: str = "http://localhost:8100"
    upload_dir: Path = COLLEGE_ROOT / "uploads"
    max_upload_mb: int = 10

    integration_api_key: str = ""
    kairos_webhook_url: str = ""
    kairos_webhook_secret: str = ""

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "DIE Campus <no-reply@campus.example.com>"

    seed_demo_password: str = ""

    @field_validator("database_url", mode="after")
    @classmethod
    def _resolve_sqlite(cls, value: str) -> str:
        prefix = "sqlite:///"
        if value.startswith(prefix) and not value.startswith(prefix + "/") and ":memory:" not in value:
            relative = value[len(prefix):]
            if not Path(relative).is_absolute():
                return prefix + (COLLEGE_ROOT / relative).resolve().as_posix()
        return value

    @field_validator("upload_dir", mode="after")
    @classmethod
    def _resolve_upload_dir(cls, value: Path) -> Path:
        return value if value.is_absolute() else (COLLEGE_ROOT / value).resolve()

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.secret_key:
        if settings.is_production:
            raise RuntimeError("CAMPUS_SECRET_KEY must be set in production")
        settings.secret_key = secrets.token_urlsafe(48)
        log.warning("CAMPUS_SECRET_KEY not set; portal sessions will not survive a restart")
    return settings


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def local_now() -> datetime:
    """Wall-clock time at the institution (naive)."""
    return datetime.now(ZoneInfo(get_settings().timezone)).replace(tzinfo=None)


def local_today() -> date:
    return local_now().date()


def to_local(moment: datetime | None) -> datetime | None:
    """Stored naive-UTC timestamp -> naive institution-local time (for display and date bucketing)."""
    if moment is None:
        return None
    return moment.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(get_settings().timezone)).replace(tzinfo=None)


def from_local(moment: datetime) -> datetime:
    """Naive institution-local time -> naive UTC (for storage)."""
    return moment.replace(tzinfo=ZoneInfo(get_settings().timezone)).astimezone(timezone.utc).replace(tzinfo=None)


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())
