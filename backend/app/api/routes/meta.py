"""Public reference data needed before onboarding (no personal data)."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.auth.dependencies import DbSession
from app.core.config import get_settings
from app.core.errors import NotFoundError
from app.models import ClassSection, ClassSubject, Institution
from app.schemas.student import ClassSectionOut
from app.services.student_service import class_view

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("/college")
def college(db: DbSession) -> dict:
    """Whether a college ERP is connected (students then sign up with their PRN) and its name."""
    enabled = get_settings().college_enabled
    return {"enabled": enabled, "institution": db.scalar(select(Institution.name).limit(1)) if enabled else None}


@router.get("/classes", response_model=list[ClassSectionOut])
def classes(db: DbSession):
    rows = db.scalars(select(ClassSection).options(selectinload(ClassSection.institution))
                      .order_by(ClassSection.year_of_study.desc(), ClassSection.code))
    return [class_view(c) for c in rows]


@router.get("/classes/{class_id}/curriculum")
def curriculum(class_id: int, db: DbSession):
    cls = db.get(ClassSection, class_id)
    if cls is None:
        raise NotFoundError("Class not found.")
    rows = db.scalars(select(ClassSubject).where(ClassSubject.class_section_id == class_id).order_by(ClassSubject.id))
    return [{"subject_id": cs.subject_id, "code": cs.subject.code, "name": cs.subject.name,
             "category": cs.subject.category.value, "credits": cs.subject.credits, "has_lab": cs.subject.has_lab,
             "is_elective": cs.is_elective, "exam_date": cs.exam_date} for cs in rows]
