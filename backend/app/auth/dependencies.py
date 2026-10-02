"""FastAPI dependencies for authentication and role-based authorization."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.tokens import decode_access_token
from app.core.errors import AuthenticationError, DomainValidationError, PermissionDeniedError
from app.db.session import get_db
from app.models import FacultyProfile, StudentProfile, User
from app.models.enums import RoleName

bearer = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Please sign in to continue.")
    claims = decode_access_token(credentials.credentials)
    user = db.get(User, claims.user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("Account not found or disabled.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: RoleName):
    def checker(user: CurrentUser) -> User:
        if user.role_name not in roles:
            raise PermissionDeniedError("You do not have access to this resource.")
        return user

    return checker


def get_current_student(db: DbSession, user: Annotated[User, Depends(require_roles(RoleName.STUDENT))]) -> StudentProfile:
    profile = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
    if profile is None:
        raise PermissionDeniedError("Student profile not found.")
    return profile


def get_onboarded_student(student: Annotated[StudentProfile, Depends(get_current_student)]) -> StudentProfile:
    if student.class_section_id is None:
        raise DomainValidationError("Complete your academic profile first.", details={"onboarding_required": True})
    return student


def get_current_faculty(db: DbSession, user: Annotated[User, Depends(require_roles(RoleName.FACULTY))]) -> FacultyProfile:
    profile = db.scalar(select(FacultyProfile).where(FacultyProfile.user_id == user.id))
    if profile is None:
        raise PermissionDeniedError("Faculty profile not found.")
    return profile


CurrentStudent = Annotated[StudentProfile, Depends(get_current_student)]
OnboardedStudent = Annotated[StudentProfile, Depends(get_onboarded_student)]
CurrentFaculty = Annotated[FacultyProfile, Depends(get_current_faculty)]
AdminUser = Annotated[User, Depends(require_roles(RoleName.ADMIN))]
