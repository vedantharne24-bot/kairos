from __future__ import annotations

import hmac
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.passwords import DUMMY_HASH, hash_password, password_problems, verify_password
from app.core.config import get_settings
from app.core.errors import AuthenticationError, ConflictError, DomainValidationError, PermissionDeniedError
from app.core.time import utcnow
from app.models import FacultyProfile, Role, StudentProfile, User
from app.models.enums import RoleName
from app.services import achievement_service

_REFERRAL_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_referral_code(db: Session) -> str:
    while True:
        code = "".join(secrets.choice(_REFERRAL_ALPHABET) for _ in range(8))
        if not db.scalar(select(User.id).where(User.referral_code == code)):
            return code


def get_role(db: Session, name: RoleName) -> Role:
    role = db.scalar(select(Role).where(Role.name == name))
    if role is None:
        role = Role(name=name, description=name.value.title())
        db.add(role)
        db.flush()
    return role


def create_user(db: Session, *, email: str, password: str, full_name: str, role: RoleName,
                referred_by: User | None = None) -> User:
    email = email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise ConflictError("An account with this email already exists.")
    problems = password_problems(password)
    if problems:
        raise DomainValidationError("Password must contain " + ", ".join(problems) + ".",
                                    details=[{"field": "password", "message": "Password is too weak"}])
    user = User(email=email, password_hash=hash_password(password), full_name=full_name.strip(),
                role=get_role(db, role), referral_code=new_referral_code(db),
                referred_by_id=referred_by.id if referred_by else None)
    db.add(user)
    db.flush()
    if role == RoleName.STUDENT:
        db.add(StudentProfile(user_id=user.id))
    elif role == RoleName.FACULTY:
        db.add(FacultyProfile(user_id=user.id))
    db.flush()
    return user


def register(db: Session, *, email: str, password: str, full_name: str, role: str, invite_code: str | None,
             referral_code: str | None) -> User:
    role_name = RoleName(role)
    if role_name == RoleName.ADMIN:
        raise PermissionDeniedError("Administrator accounts cannot be self-registered.")
    if role_name == RoleName.FACULTY:
        expected = get_settings().faculty_invite_code
        if not expected or not invite_code or not hmac.compare_digest(expected, invite_code.strip()):
            raise PermissionDeniedError("A valid faculty invite code from your institution is required.")
    referrer = None
    if referral_code:
        referrer = db.scalar(select(User).where(User.referral_code == referral_code.strip().upper()))
    user = create_user(db, email=email, password=password, full_name=full_name, role=role_name, referred_by=referrer)
    if referrer is not None:
        achievement_service.after_referral(db, referrer)
    db.commit()
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        verify_password(password, DUMMY_HASH)  # equalise timing to avoid account enumeration
        raise AuthenticationError("Incorrect email or password.")
    if not verify_password(password, user.password_hash):
        raise AuthenticationError("Incorrect email or password.")
    if not user.is_active:
        raise AuthenticationError("This account has been disabled.")
    user.last_login_at = utcnow()
    return user
