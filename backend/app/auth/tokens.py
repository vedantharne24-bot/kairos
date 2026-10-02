"""JWT access tokens and opaque, rotating refresh tokens.

* Access token: short-lived JWT (``sub`` = user id, ``role``), sent as ``Authorization: Bearer``.
* Refresh token: random 256-bit string in an httpOnly cookie; only its SHA-256 is stored.
  Each refresh rotates it. Presenting an already-rotated token revokes the whole token family
  (refresh-token reuse detection).
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AuthenticationError
from app.core.time import utcnow
from app.models import RefreshToken, User

REFRESH_COOKIE = "kairos_refresh"


@dataclass
class AccessTokenClaims:
    user_id: int
    role: str


def create_access_token(user: User) -> tuple[str, int]:
    settings = get_settings()
    now = datetime.now(timezone.utc)  # aware: .timestamp() on a naive datetime would assume local time
    expires_in = settings.access_token_minutes * 60
    payload = {
        "sub": str(user.id),
        "role": user.role_name.value,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
        "type": "access",
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expires_in


def decode_access_token(token: str) -> AccessTokenClaims:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm],
                             options={"require": ["exp", "sub"]})
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Your session has expired. Please sign in again.") from exc
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid authentication token.") from exc
    if payload.get("type") != "access":
        raise AuthenticationError("Invalid authentication token.")
    return AccessTokenClaims(user_id=int(payload["sub"]), role=str(payload.get("role", "")))


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_refresh_token(db: Session, user: User, user_agent: str = "", family_id: str | None = None) -> str:
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    db.add(RefreshToken(
        user_id=user.id,
        token_hash=_hash(token),
        family_id=family_id or str(uuid.uuid4()),
        expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
        user_agent=user_agent[:255],
    ))
    return token


def rotate_refresh_token(db: Session, token: str, user_agent: str = "") -> tuple[User, str]:
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == _hash(token)))
    if record is None:
        raise AuthenticationError("Session not found. Please sign in again.")
    now = utcnow()
    if record.revoked_at is not None:
        # A rotated token was replayed: assume theft and end every session in this family.
        db.execute(update(RefreshToken).where(RefreshToken.family_id == record.family_id,
                                              RefreshToken.revoked_at.is_(None)).values(revoked_at=now))
        db.commit()
        raise AuthenticationError("Session is no longer valid. Please sign in again.")
    if record.expires_at <= now:
        raise AuthenticationError("Your session has expired. Please sign in again.")
    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("Account is disabled.")
    record.revoked_at = now
    new_token = issue_refresh_token(db, user, user_agent, family_id=record.family_id)
    return user, new_token


def revoke_refresh_token(db: Session, token: str) -> None:
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == _hash(token)))
    if record is not None and record.revoked_at is None:
        db.execute(update(RefreshToken).where(RefreshToken.family_id == record.family_id,
                                              RefreshToken.revoked_at.is_(None)).values(revoked_at=utcnow()))
