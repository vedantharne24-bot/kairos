"""Shared helpers for the server-rendered portals."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from fastapi import HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from campus.config import PACKAGE_ROOT, get_settings, local_today, to_local, utcnow
from campus.models import ASSESSMENT_LABELS, ClassSection, Offering, Staff, Student, User
from campus.security import csrf_token, pop_flashes

templates = Jinja2Templates(directory=str(PACKAGE_ROOT / "templates"))


def _local(moment: datetime | None, fmt: str = "%d %b %Y, %I:%M %p") -> str:
    local = to_local(moment)
    return local.strftime(fmt).replace(" 0", " ").lstrip("0") if local else "—"


def _date(day: date | None, fmt: str = "%a %d %b %Y") -> str:
    return day.strftime(fmt) if day else "—"


def _num(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}".rstrip("0").rstrip(".") if digits else f"{value:.0f}"


templates.env.filters.update(local=_local, date=_date, num=_num)
templates.env.globals.update(ASSESSMENT_LABELS=ASSESSMENT_LABELS)


def render(request: Request, name: str, context: dict[str, Any] | None = None, status_code: int = 200,
           user: User | None = None) -> HTMLResponse:
    settings = get_settings()
    ctx = {
        "request": request, "user": user, "csrf": csrf_token(request), "flashes": pop_flashes(request),
        "institution": settings.institution_name, "today": local_today(), "now": utcnow(),
        "dev_mode": not settings.is_production, "portal": "",
        **(context or {}),
    }
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)


def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=status.HTTP_303_SEE_OTHER)


def staff_of(db: Session, user: User) -> Staff:
    staff = db.scalar(select(Staff).where(Staff.user_id == user.id))
    if staff is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No staff record is linked to this account.")
    return staff


def student_of(db: Session, user: User) -> Student:
    student = db.scalar(select(Student).where(Student.user_id == user.id))
    if student is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No student record is linked to this account.")
    return student


def taught_offering(db: Session, user: User, offering_id: int) -> Offering:
    """An offering the signed-in teacher teaches (admins may manage any)."""
    offering = db.get(Offering, offering_id)
    if offering is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Course not found.")
    if user.role == "admin":
        return offering
    if offering.teacher_id != staff_of(db, user).id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You don't teach this course.")
    return offering


def teaching(db: Session, staff: Staff) -> list[Offering]:
    return list(db.scalars(select(Offering).join(ClassSection).where(Offering.teacher_id == staff.id)
                           .order_by(ClassSection.code, Offering.id)))


def mentored(db: Session, staff: Staff) -> list[ClassSection]:
    return list(db.scalars(select(ClassSection).where(ClassSection.mentor_id == staff.id).order_by(ClassSection.code)))
