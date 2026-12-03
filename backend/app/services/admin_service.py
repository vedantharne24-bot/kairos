"""Institution administration: curriculum/exam dates and faculty-to-class access.

Faculty can only see analytics for classes linked here, so this is the control point for
who sees what; every change is explicit and reversible.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.errors import ConflictError, DomainValidationError, NotFoundError
from app.models import ClassSection, ClassSubject, FacultyClass, FacultyProfile, StudentProfile
from app.models.enums import FacultyRole


def _assignment_view(link: FacultyClass) -> dict[str, Any]:
    return {
        "id": link.id,
        "faculty_id": link.faculty_id,
        "faculty_name": link.faculty.user.full_name,
        "faculty_email": link.faculty.user.email,
        "class_section_id": link.class_section_id,
        "class_code": link.class_section.code,
        "source": link.source,
        "subject_id": link.subject_id,
        "subject_code": link.subject.code if link.subject else None,
        "subject_name": link.subject.name if link.subject else None,
        "role": link.role.value,
    }


def _links_query():
    return select(FacultyClass).options(
        selectinload(FacultyClass.faculty).selectinload(FacultyProfile.user),
        selectinload(FacultyClass.class_section),
        selectinload(FacultyClass.subject),
    )


def list_classes(db: Session) -> list[dict[str, Any]]:
    classes = list(db.scalars(
        select(ClassSection).options(selectinload(ClassSection.institution),
                                     selectinload(ClassSection.curriculum).selectinload(ClassSubject.subject))
        .order_by(ClassSection.year_of_study.desc(), ClassSection.code)
    ))
    counts = dict(db.execute(select(StudentProfile.class_section_id, func.count(StudentProfile.id))
                             .group_by(StudentProfile.class_section_id)).all())
    links: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for link in db.scalars(_links_query().order_by(FacultyClass.id)):
        links[link.class_section_id].append(_assignment_view(link))
    return [
        {
            "id": c.id, "code": c.code, "name": c.name, "program": c.program, "semester": c.semester,
            "academic_year": c.academic_year, "institution": c.institution.name if c.institution else None,
            "student_count": counts.get(c.id, 0),
            "curriculum": [
                {"id": cs.id, "subject_id": cs.subject_id, "code": cs.subject.code, "name": cs.subject.name,
                 "exam_date": cs.exam_date, "planned_lectures": cs.planned_lectures, "is_elective": cs.is_elective}
                for cs in sorted(c.curriculum, key=lambda cs: (cs.exam_date is None, cs.exam_date, cs.id))
            ],
            "faculty": links.get(c.id, []),
        }
        for c in classes
    ]


def update_class_subject(db: Session, class_subject_id: int, changes: dict[str, Any]) -> ClassSubject:
    if get_settings().college_enabled:
        raise ConflictError("Exam dates and planned lectures come from the college ERP and sync automatically. "
                            "Change them in the college system.", details={"managed_by": "college"})
    row = db.get(ClassSubject, class_subject_id)
    if row is None:
        raise NotFoundError("Curriculum entry not found.")
    for key, value in changes.items():
        setattr(row, key, value)
    db.commit()
    return row


def list_faculty(db: Session) -> list[dict[str, Any]]:
    links: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for link in db.scalars(_links_query().order_by(FacultyClass.id)):
        links[link.faculty_id].append(_assignment_view(link))
    faculty = db.scalars(select(FacultyProfile).options(selectinload(FacultyProfile.user)).order_by(FacultyProfile.id))
    return [
        {"id": f.id, "name": f.user.full_name, "email": f.user.email, "department": f.department,
         "designation": f.designation, "employee_code": f.employee_code, "assignments": links.get(f.id, []),
         "college_linked": f.college_linked_at is not None}
        for f in faculty
    ]


def assign(db: Session, faculty_id: int, class_section_id: int, subject_id: int | None) -> dict[str, Any]:
    if db.get(FacultyProfile, faculty_id) is None:
        raise NotFoundError("Faculty member not found.")
    if db.get(ClassSection, class_section_id) is None:
        raise NotFoundError("Class not found.")
    if subject_id is not None:
        in_curriculum = db.scalar(select(ClassSubject.id).where(ClassSubject.class_section_id == class_section_id,
                                                                ClassSubject.subject_id == subject_id))
        if not in_curriculum:
            raise DomainValidationError("That subject is not part of this class's curriculum.",
                                        details=[{"field": "subject_id", "message": "Not in curriculum"}])
    duplicate = db.scalar(select(FacultyClass.id).where(
        FacultyClass.faculty_id == faculty_id, FacultyClass.class_section_id == class_section_id,
        FacultyClass.subject_id.is_(None) if subject_id is None else FacultyClass.subject_id == subject_id))
    if duplicate:
        raise ConflictError("This faculty member already has that assignment.")
    link = FacultyClass(faculty_id=faculty_id, class_section_id=class_section_id, subject_id=subject_id,
                        role=FacultyRole.MENTOR if subject_id is None else FacultyRole.SUBJECT_TEACHER)
    db.add(link)
    db.commit()
    link = db.scalars(_links_query().where(FacultyClass.id == link.id)).one()
    return _assignment_view(link)


def unassign(db: Session, assignment_id: int) -> None:
    link = db.get(FacultyClass, assignment_id)
    if link is None:
        raise NotFoundError("Assignment not found.")
    if link.source == "college":
        raise ConflictError("This access follows the college timetable (mentor / subject teacher) and is kept in "
                            "sync automatically. Change the timetable in the college system.")
    db.delete(link)
    db.commit()
