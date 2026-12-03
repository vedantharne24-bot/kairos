"""Portal authentication (signed session cookie), CSRF protection, flash messages and API-key auth."""

from __future__ import annotations

import hmac
import secrets
from typing import Annotated

import bcrypt
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from campus.config import get_settings
from campus.db import get_db
from campus.models import User


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


class LoginRequired(Exception):
    """Raised by portal dependencies; turned into a redirect to the login page."""

    def __init__(self, next_path: str):
        self.next_path = next_path


class Forbidden(Exception):
    pass


def csrf_token(request: Request) -> str:
    token = request.session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf"] = token
    return token


async def require_csrf(request: Request) -> None:
    """Every state-changing portal form carries the session's CSRF token."""
    form = await request.form()
    sent = str(form.get("csrf", ""))
    expected = request.session.get("csrf", "")
    if not expected or not hmac.compare_digest(sent, expected):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Your form expired. Go back, refresh the page and try again.")


def flash(request: Request, message: str, category: str = "ok") -> None:
    # Reassign (not mutate in place): the session cookie is only re-sent when a key is set.
    request.session["flash"] = [*request.session.get("flash", []), [category, message]]


def pop_flashes(request: Request) -> list[list[str]]:
    return request.session.pop("flash", [])


def login_user(request: Request, user: User) -> None:
    request.session.clear()
    request.session["uid"] = user.id
    csrf_token(request)


def current_user(request: Request, db: Annotated[Session, Depends(get_db)]) -> User:
    uid = request.session.get("uid")
    user = db.get(User, uid) if uid else None
    if user is None or not user.is_active:
        raise LoginRequired(request.url.path)
    return user


def require_role(*roles: str):
    def dependency(user: Annotated[User, Depends(current_user)]) -> User:
        if user.role not in roles:
            raise Forbidden()
        return user
    return dependency


CurrentUser = Annotated[User, Depends(current_user)]
FacultyUser = Annotated[User, Depends(require_role("faculty"))]
StudentUser = Annotated[User, Depends(require_role("student"))]
AdminUser = Annotated[User, Depends(require_role("admin"))]
Db = Annotated[Session, Depends(get_db)]
Csrf = Depends(require_csrf)


def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    expected = get_settings().integration_api_key
    if not expected:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The integration API is disabled.")
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or invalid API key.")
