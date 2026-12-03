from __future__ import annotations

from fastapi import APIRouter, Request, Response, status

from app.auth.dependencies import CurrentUser, DbSession
from app.auth.tokens import REFRESH_COOKIE, create_access_token, issue_refresh_token, revoke_refresh_token, rotate_refresh_token
from app.core.config import get_settings
from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.rate_limit import login_limiter, register_limiter
from app.models import User
from app.models.enums import RoleName
from app.schemas.auth import LoginIn, RegisterIn, TokenOut, UserOut
from app.schemas.common import Message
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def user_out(user: User) -> UserOut:
    needs_onboarding = (user.role_name == RoleName.STUDENT and user.student_profile is not None
                        and user.student_profile.onboarding_completed_at is None)
    return UserOut(id=user.id, email=user.email, full_name=user.full_name, role=user.role_name.value,
                   referral_code=user.referral_code, created_at=user.created_at, needs_onboarding=needs_onboarding)


def _set_refresh_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(REFRESH_COOKIE, token, max_age=settings.refresh_token_days * 86400, httponly=True,
                        secure=settings.cookie_secure, samesite="lax", path=f"{settings.api_prefix}/auth")


def _token_response(db, user: User, response: Response, request: Request) -> TokenOut:
    refresh = issue_refresh_token(db, user, request.headers.get("user-agent", ""))
    db.commit()
    _set_refresh_cookie(response, refresh)
    access, expires = create_access_token(user)
    return TokenOut(access_token=access, expires_in=expires, user=user_out(user))


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(data: RegisterIn, request: Request, response: Response, db: DbSession):
    """Create a student account (or a faculty account with an institution invite code).

    With a college ERP connected, students sign up through ``/auth/register/college/*`` instead, so that every
    student account belongs to someone in the college's records and arrives with their data already imported.
    """
    if data.role == "student" and get_settings().college_enabled:
        raise PermissionDeniedError("Students sign up with their college PRN so their records can be imported.",
                                    details={"college_signup": True})
    register_limiter.hit(_client_ip(request))
    user = auth_service.register(db, email=data.email, password=data.password, full_name=data.full_name,
                                 role=data.role, invite_code=data.invite_code, referral_code=data.referral_code)
    return _token_response(db, user, response, request)


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, request: Request, response: Response, db: DbSession):
    login_limiter.hit(f"{_client_ip(request)}:{data.email.lower()}")
    user = auth_service.authenticate(db, data.email, data.password)
    return _token_response(db, user, response, request)


@router.post("/refresh", response_model=TokenOut)
def refresh(request: Request, response: Response, db: DbSession):
    """Exchange the httpOnly refresh cookie for a new access token (the refresh token rotates)."""
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise AuthenticationError("No active session.")
    user, new_refresh = rotate_refresh_token(db, token, request.headers.get("user-agent", ""))
    db.commit()
    _set_refresh_cookie(response, new_refresh)
    access, expires = create_access_token(user)
    return TokenOut(access_token=access, expires_in=expires, user=user_out(user))


@router.post("/logout", response_model=Message)
def logout(request: Request, response: Response, db: DbSession):
    token = request.cookies.get(REFRESH_COOKIE)
    if token:
        revoke_refresh_token(db, token)
        db.commit()
    response.delete_cookie(REFRESH_COOKIE, path=f"{get_settings().api_prefix}/auth")
    return Message(message="Signed out.")


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user_out(user)
