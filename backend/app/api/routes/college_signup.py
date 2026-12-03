"""Student sign-up through the college ERP.

When a college is connected, a student account can only be created for someone who is in the college's records:

1. ``POST /auth/register/college/start`` — full name + PRN. If they match a record, the college emails a 6-digit code to
   the college address on file (shown masked).
2. ``POST /auth/register/college/verify`` — the code + a password. Kairos creates the account with the student's
   **college email and name from the ERP**, links the PRN and imports everything (class, subjects, attendance, marks,
   assignments, results) in the same request, then signs them in.

The emailed code proves the person controls that college mailbox, so knowing a classmate's PRN is not enough.
"""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, EmailStr, Field, TypeAdapter, ValidationError
from sqlalchemy import func, select

from app.api.routes.auth import _client_ip, _token_response
from app.auth.dependencies import DbSession
from app.auth.passwords import password_problems
from app.core.config import get_settings
from app.core.errors import ConflictError, DomainValidationError, NotFoundError
from app.core.rate_limit import college_link_limiter, register_limiter
from app.core.time import utcnow
from app.integrations.college import sync
from app.integrations.college.client import get_client
from app.models import IntegrationState, StudentProfile, User
from app.schemas.auth import TokenOut
from app.services import auth_service

router = APIRouter(prefix="/auth/register/college", tags=["auth"])

SIGNUP_TTL = timedelta(minutes=10)
_EMAIL = TypeAdapter(EmailStr)


class SignupStartIn(BaseModel):
    prn: str = Field(min_length=3, max_length=30, description="College PRN")
    full_name: str = Field(min_length=2, max_length=120, description="Name as in college records")


class SignupVerifyIn(BaseModel):
    challenge_id: str = Field(min_length=8, max_length=64)
    code: str = Field(min_length=4, max_length=12)
    password: str = Field(min_length=8, max_length=72)
    referral_code: str | None = Field(default=None, max_length=16)


def _mask(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:2]}{'*' * max(3, len(local) - 3)}{local[-1:]}@{domain}"


def _require_college() -> None:
    if not get_settings().college_enabled:
        raise DomainValidationError("No college system is connected; use the regular sign-up form.")


@router.post("/start", status_code=status.HTTP_201_CREATED)
def start(data: SignupStartIn, request: Request, db: DbSession) -> dict:
    """Step 1: find the student's college record and email them a one-time code."""
    _require_college()
    college_link_limiter.hit(f"signup:{_client_ip(request)}")
    prn = data.prn.strip().upper()
    existing = db.scalar(select(User.email).join(StudentProfile).where(func.upper(StudentProfile.prn) == prn))
    if existing:
        raise ConflictError(f"There is already a Kairos account for this PRN. Sign in with {_mask(existing)}.",
                            details={"sign_in": True})
    challenge = get_client().start_challenge("student", prn, data.full_name.strip())
    db.add(IntegrationState(key=f"signup:{challenge['challenge_id']}", value=prn, lease_until=utcnow() + SIGNUP_TTL))
    db.commit()
    return challenge


@router.post("/verify", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def verify(data: SignupVerifyIn, request: Request, response: Response, db: DbSession):
    """Step 2: confirm the code, create the account from the college record, import everything and sign in."""
    _require_college()
    register_limiter.hit(_client_ip(request))
    binding = db.get(IntegrationState, f"signup:{data.challenge_id}")
    if binding is None or (binding.lease_until or utcnow()) < utcnow():
        raise NotFoundError("This sign-up request has expired. Start again.")
    problems = password_problems(data.password)
    if problems:  # checked before the code is spent
        raise DomainValidationError("Password must contain " + ", ".join(problems) + ".",
                                    details=[{"field": "password", "message": "Password is too weak"}])
    client = get_client()
    verified = client.verify_challenge(data.challenge_id, data.code.strip())
    prn = verified["identifier"]
    if prn != binding.value:
        raise NotFoundError("This sign-up request does not match. Start again.")
    record = client.student(prn)
    email = record["email"].strip().lower()
    try:
        _EMAIL.validate_python(email)  # the same rule as sign-in, so the account is usable
    except ValidationError as exc:
        raise DomainValidationError("The college email on your record can't be used to sign in. "
                                    "Ask the college office to correct it.") from exc
    if db.scalar(select(User.id).where(User.email == email)) or db.scalar(
            select(StudentProfile.id).where(StudentProfile.prn == prn)):
        raise ConflictError(f"You already have a Kairos account. Sign in with {_mask(email)}.", details={"sign_in": True})
    user = auth_service.register(db, email=email, password=data.password, full_name=record["full_name"],
                                 role="student", invite_code=None, referral_code=data.referral_code)
    db.refresh(user)
    try:
        sync.link_student(db, user.student_profile, prn, client)
    except Exception:  # never leave an account without its college data: undo and let the student retry
        db.rollback()
        db.delete(db.get(User, user.id))
        db.commit()
        raise
    db.delete(binding)
    db.commit()
    db.refresh(user)
    return _token_response(db, user, response, request)
