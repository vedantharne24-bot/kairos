"""College ERP link: verify identity by emailed code, then everything syncs automatically."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Header, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.auth.dependencies import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.errors import AuthenticationError, DomainValidationError, NotFoundError
from app.core.rate_limit import college_link_limiter as link_limiter
from app.core.rate_limit import college_sync_limiter as sync_limiter
from app.core.time import utcnow
from app.integrations.college import sync
from app.integrations.college.client import get_client
from app.integrations.college.scheduler import run_once
from app.models import FacultyProfile, IntegrationState, Institution, StudentProfile, User
from app.models.enums import RoleName

router = APIRouter(tags=["college"])

CHALLENGE_TTL = timedelta(minutes=10)


class LinkStartIn(BaseModel):
    identifier: str = Field(min_length=3, max_length=30, description="College PRN (students) or staff ID (faculty)")
    full_name: str = Field(min_length=2, max_length=120)


class LinkVerifyIn(BaseModel):
    challenge_id: str = Field(min_length=8, max_length=64)
    code: str = Field(min_length=4, max_length=12)


def _profile(db, user: User) -> StudentProfile | FacultyProfile:
    model = StudentProfile if user.role_name == RoleName.STUDENT else FacultyProfile
    profile = db.scalar(select(model).where(model.user_id == user.id))
    if profile is None or user.role_name == RoleName.ADMIN:
        raise DomainValidationError("Only student and faculty accounts link to college records.")
    return profile


def status_view(db, user: User) -> dict[str, Any]:
    settings = get_settings()
    institution = db.scalar(select(Institution.name).limit(1))
    view: dict[str, Any] = {"enabled": settings.college_enabled, "institution": institution, "linked": False,
                            "identifier": None, "linked_at": None, "synced_at": None}
    if user.role_name == RoleName.STUDENT:
        p = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
        if p is not None and p.prn:
            view.update(linked=True, identifier=p.prn, linked_at=p.college_linked_at, synced_at=p.college_synced_at)
    elif user.role_name == RoleName.FACULTY:
        p = db.scalar(select(FacultyProfile).where(FacultyProfile.user_id == user.id))
        if p is not None and p.college_linked_at:
            view.update(linked=True, identifier=p.employee_code, linked_at=p.college_linked_at)
    return view


@router.get("/college/status")
def college_status(user: CurrentUser, db: DbSession) -> dict[str, Any]:
    """Whether a college system is connected, and whether this account is linked to its record."""
    return status_view(db, user)


@router.post("/college/link/start", status_code=status.HTTP_201_CREATED)
def start_link(data: LinkStartIn, user: CurrentUser, db: DbSession) -> dict[str, Any]:
    """Step 1: the college emails a one-time code to the address on record if name and ID match."""
    _profile(db, user)
    link_limiter.hit(f"user:{user.id}")
    kind = "student" if user.role_name == RoleName.STUDENT else "staff"
    challenge = get_client().start_challenge(kind, data.identifier.strip(), data.full_name.strip())
    # Bind the challenge to this account so it cannot be completed from another session.
    db.add(IntegrationState(key=f"challenge:{challenge['challenge_id']}", value=f"{user.id}:{kind}",
                            lease_until=utcnow() + CHALLENGE_TTL))
    db.commit()
    return challenge


@router.post("/college/link/verify")
def verify_link(data: LinkVerifyIn, user: CurrentUser, db: DbSession) -> dict[str, Any]:
    """Step 2: confirm the code, link the account and import every record from the college."""
    profile = _profile(db, user)
    link_limiter.hit(f"user:{user.id}")
    binding = db.get(IntegrationState, f"challenge:{data.challenge_id}")
    if binding is None or not (binding.value or "").startswith(f"{user.id}:") or (binding.lease_until or utcnow()) < utcnow():
        raise NotFoundError("This verification request has expired. Request a new code.")
    verified = get_client().verify_challenge(data.challenge_id, data.code.strip())
    db.delete(binding)
    db.commit()
    if isinstance(profile, StudentProfile):
        result = sync.link_student(db, profile, verified["identifier"]).as_dict()
    else:
        result = {"assignments": sync.link_faculty(db, profile, verified["identifier"])}
    return {"status": status_view(db, user), "imported": result}


@router.post("/college/sync")
def sync_now(user: CurrentUser, db: DbSession) -> dict[str, Any]:
    """Pull the latest records for the signed-in student / faculty member right now."""
    profile = _profile(db, user)
    sync_limiter.hit(f"user:{user.id}")
    if isinstance(profile, StudentProfile):
        result = sync.sync_student(db, profile).as_dict()
    else:
        if not profile.college_linked_at:
            raise DomainValidationError("Link your staff record first.")
        result = {"assignments": sync.sync_faculty(db, profile)}
    return {"status": status_view(db, user), "imported": result}


def _verify_signature(secret: str, timestamp: str | None, signature: str | None, body: bytes) -> None:
    if not secret:
        raise AuthenticationError("Webhooks are not configured.")
    if not timestamp or not signature or not timestamp.isdigit() or abs(time.time() - int(timestamp)) > 300:
        raise AuthenticationError("Stale or unsigned webhook.")
    expected = "sha256=" + hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise AuthenticationError("Invalid webhook signature.")


@router.post("/integrations/college/webhook", status_code=status.HTTP_202_ACCEPTED)
async def college_webhook(request: Request, background: BackgroundTasks,
                          x_campus_timestamp: str | None = Header(default=None),
                          x_campus_signature: str | None = Header(default=None)) -> dict[str, Any]:
    """Signed "changes available" notification from the college. Kairos then pulls the change feed."""
    body = await request.body()
    _verify_signature(get_settings().college_webhook_secret, x_campus_timestamp, x_campus_signature, body)
    try:
        event = json.loads(body or b"{}").get("event")
    except ValueError:
        event = None
    if event == "changes.available":
        background.add_task(run_once, "webhook")
    return {"accepted": True}
