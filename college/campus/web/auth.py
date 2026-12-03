"""Home, sign-in, the development mailbox and the ERP admin console."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, status
from sqlalchemy import func, or_, select

from campus import changes
from campus.config import get_settings, local_today
from campus.models import (
    ChangeEvent,
    ClassSection,
    Offering,
    OutboxEmail,
    Student,
    User,
)
from campus.security import AdminUser, Csrf, Db, flash, login_user, verify_password
from campus.web.common import redirect, render

router = APIRouter()

HOME_FOR_ROLE = {"student": "/sis/me", "faculty": "/sis", "admin": "/admin"}


def _signed_in(request: Request, db) -> User | None:
    uid = request.session.get("uid")
    return db.get(User, uid) if uid else None


@router.get("/", include_in_schema=False)
def home(request: Request, db: Db):
    user = _signed_in(request, db)
    if user is not None:
        return redirect(HOME_FOR_ROLE[user.role])
    return render(request, "home.html")


@router.get("/login", include_in_schema=False)
def login_page(request: Request, next: str = ""):
    return render(request, "home.html", {"next": next})


@router.post("/login", include_in_schema=False, dependencies=[Csrf])
def login(request: Request, db: Db, email: Annotated[str, Form()], password: Annotated[str, Form()],
          next: Annotated[str, Form()] = ""):
    user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        flash(request, "Email or password is incorrect.", "error")
        return render(request, "home.html", {"next": next, "email": email}, status_code=401)
    login_user(request, user)
    target = next if next.startswith("/") and not next.startswith("//") else HOME_FOR_ROLE[user.role]
    return redirect(target)


@router.post("/logout", include_in_schema=False, dependencies=[Csrf])
def logout(request: Request):
    request.session.clear()
    return redirect("/")


@router.get("/dev/mailbox", include_in_schema=False)
def mailbox(request: Request, db: Db, to: str = ""):
    """Development only: emails the ERP 'sent' (there is no SMTP server in development)."""
    if get_settings().is_production:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    query = select(OutboxEmail).order_by(OutboxEmail.id.desc()).limit(30)
    if to.strip():
        query = query.where(OutboxEmail.to_address.ilike(f"%{to.strip()}%"))
    return render(request, "mailbox.html", {"emails": list(db.scalars(query)), "to": to,
                                            "user": _signed_in(request, db)})


# --- ERP admin ---------------------------------------------------------------------------------------
@router.get("/admin", include_in_schema=False)
def admin_home(request: Request, user: AdminUser, db: Db, q: str = ""):
    settings = get_settings()
    students_query = select(Student).join(User).join(ClassSection).order_by(ClassSection.code, Student.roll_no)
    if q.strip():
        needle = f"%{q.strip()}%"
        students_query = students_query.where(or_(User.full_name.ilike(needle), Student.prn.ilike(needle),
                                                  Student.roll_no.ilike(needle)))
    classes = list(db.scalars(select(ClassSection).order_by(ClassSection.code)))
    context = {
        "portal": "admin", "q": q, "classes": classes,
        "students": list(db.scalars(students_query.limit(200))),
        "student_count": db.scalar(select(func.count(Student.id))),
        "events": list(db.scalars(select(ChangeEvent).order_by(ChangeEvent.id.desc()).limit(12))),
        "event_count": db.scalar(select(func.count(ChangeEvent.id))),
        "integration": {"api": bool(settings.integration_api_key), "webhook": settings.kairos_webhook_url or None},
    }
    return render(request, "admin/home.html", context, user=user)


@router.post("/admin/offerings/{offering_id}", include_in_schema=False, dependencies=[Csrf])
def update_offering(request: Request, offering_id: int, user: AdminUser, db: Db,
                    exam_date: Annotated[str, Form()] = "", planned_lectures: Annotated[str, Form()] = ""):
    offering = db.get(Offering, offering_id)
    if offering is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    try:
        new_date = date.fromisoformat(exam_date) if exam_date else None
        new_planned = int(planned_lectures) if planned_lectures else None
    except ValueError:
        flash(request, "Enter a valid date and number of lectures.", "error")
        return redirect("/admin#exams")
    if new_date is not None and new_date < local_today():
        flash(request, "The exam date cannot be in the past.", "error")
        return redirect("/admin#exams")
    if new_planned is not None and not 1 <= new_planned <= 120:
        flash(request, "Planned lectures must be between 1 and 120.", "error")
        return redirect("/admin#exams")
    if (offering.exam_date, offering.planned_lectures) != (new_date, new_planned):
        offering.exam_date, offering.planned_lectures = new_date, new_planned
        changes.emit(db, "catalog", class_code=offering.class_section.code, course_code=offering.course.code)
        db.commit()
        changes.notify()
        flash(request, f"{offering.label}: exam schedule updated. Connected apps are notified automatically.")
    return redirect("/admin#exams")
