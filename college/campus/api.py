"""Integration API (v1) — what connected systems such as Kairos may read.

Authentication: ``X-API-Key`` header (``CAMPUS_INTEGRATION_API_KEY``). Personal records are only
returned by PRN / staff ID; a connected app learns those IDs through :mod:`identity verification
<campus.services.identity>`, so it can only fetch people who proved who they are (or that the
institution provisioned through the roster endpoint).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from campus.config import get_settings
from campus.models import (
    Assignment,
    ChangeEvent,
    ClassSection,
    Course,
    CourseResult,
    Enrollment,
    Mark,
    Offering,
    SemesterResult,
    Staff,
    Student,
    Submission,
)
from campus.security import Db, require_api_key
from campus.services import identity
from campus.services.attendance import student_sessions

router = APIRouter(prefix="/api/v1", tags=["integration"], dependencies=[Depends(require_api_key)])


def _iso(moment: datetime | None) -> str | None:
    return None if moment is None else moment.isoformat(timespec="seconds") + "Z"


def _student_or_404(db, prn: str) -> Student:
    student = db.scalar(select(Student).where(func.upper(Student.prn) == prn.strip().upper()))
    if student is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No student with that PRN.")
    return student


@router.get("/catalog")
def catalog(db: Db) -> dict[str, Any]:
    """Institution, courses (with syllabus units) and classes (with this semester's offerings)."""
    settings = get_settings()
    courses = db.scalars(select(Course).options(selectinload(Course.units)).order_by(Course.code))
    classes = db.scalars(select(ClassSection).options(selectinload(ClassSection.offerings)).order_by(ClassSection.code))
    staff_ids = {s.id: s.staff_id for s in db.scalars(select(Staff))}
    academic_year = None
    class_rows = []
    for cls in classes:
        academic_year = academic_year or cls.academic_year
        class_rows.append({
            "code": cls.code, "name": cls.name, "program": cls.program, "year_of_study": cls.year_of_study,
            "semester": cls.semester, "academic_year": cls.academic_year,
            "mentor_staff_id": staff_ids.get(cls.mentor_id),
            "offerings": [{"course_code": o.course.code, "is_elective": o.is_elective,
                           "exam_date": o.exam_date.isoformat() if o.exam_date else None,
                           "planned_lectures": o.planned_lectures, "teacher_staff_id": staff_ids.get(o.teacher_id)}
                          for o in cls.offerings],
        })
    return {
        "institution": {"code": settings.institution_code, "name": settings.institution_name,
                        "city": settings.institution_city},
        "academic_year": academic_year,
        "courses": [{"code": c.code, "name": c.name, "category": c.category, "credits": c.credits,
                     "has_lab": c.has_lab, "internal_max": c.internal_max, "lab_max": c.lab_max,
                     "lectures_per_week": c.lectures_per_week, "description": c.description,
                     "prerequisite_code": c.prerequisite_code,
                     "units": [{"unit_no": u.unit_no, "name": u.name, "weightage_pct": u.weightage_pct}
                               for u in c.units]}
                    for c in courses],
        "classes": class_rows,
    }


@router.get("/roster")
def roster(db: Db, class_code: str | None = None) -> list[dict[str, Any]]:
    """Every enrolled student (for institution-wide provisioning)."""
    query = select(Student).join(ClassSection).order_by(ClassSection.code, Student.roll_no)
    if class_code:
        query = query.where(ClassSection.code == class_code)
    return [{"prn": s.prn, "full_name": s.user.full_name, "email": s.user.email, "class_code": s.class_section.code,
             "roll_no": s.roll_no} for s in db.scalars(query)]


@router.get("/students/{prn}")
def student_record(prn: str, db: Db) -> dict[str, Any]:
    """Student Information System record: enrolment, lecture-by-lecture attendance, marks and past results."""
    student = _student_or_404(db, prn)
    sessions = student_sessions(db, student)
    offering_ids = [e.offering_id for e in student.enrollments]
    marks: dict[int, list[dict[str, Any]]] = {oid: [] for oid in offering_ids}
    for mark in db.scalars(select(Mark).where(Mark.student_id == student.id)):
        a = mark.assessment
        marks.setdefault(a.offering_id, []).append({
            "id": a.id, "kind": a.kind, "title": a.title, "max_marks": a.max_marks, "marks": mark.marks,
            "held_on": a.held_on.isoformat()})
    courses = []
    for enrollment in sorted(student.enrollments, key=lambda e: e.offering.course.code):
        o = enrollment.offering
        lecture_rows = sessions.get(o.id, [])
        courses.append({
            "course_code": o.course.code, "is_elective": o.is_elective,
            "attendance": {"attended": sum(1 for _, p in lecture_rows if p), "held": len(lecture_rows),
                           "sessions": [{"date": s.held_on.isoformat(), "present": p} for s, p in lecture_rows]},
            "assessments": sorted(marks.get(o.id, []), key=lambda m: (m["held_on"], m["id"])),
        })
    cls = student.class_section
    return {
        "prn": student.prn, "full_name": student.user.full_name, "email": student.user.email,
        "roll_no": student.roll_no,
        "class": {"code": cls.code, "name": cls.name, "program": cls.program, "year_of_study": cls.year_of_study,
                  "semester": cls.semester, "academic_year": cls.academic_year},
        "courses": courses,
        "semester_results": [{"semester": r.semester, "sgpa": r.sgpa, "backlogs": r.backlogs,
                              "declared_on": r.declared_on.isoformat()}
                             for r in db.scalars(select(SemesterResult).where(SemesterResult.student_id == student.id)
                                                 .order_by(SemesterResult.semester))],
        "course_results": [{"course_code": r.course_code, "semester": r.semester, "percentage": r.percentage,
                            "grade": r.grade}
                           for r in db.scalars(select(CourseResult).where(CourseResult.student_id == student.id)
                                               .order_by(CourseResult.semester, CourseResult.course_code))],
    }


@router.get("/students/{prn}/coursework")
def student_coursework(prn: str, db: Db) -> dict[str, Any]:
    """Assignment Portal record: every released assignment in the student's courses, with their submission."""
    student = _student_or_404(db, prn)
    offerings = {e.offering_id: e.offering for e in db.scalars(select(Enrollment).where(Enrollment.student_id == student.id))}
    submissions = {s.assignment_id: s for s in db.scalars(select(Submission).where(Submission.student_id == student.id))}
    by_course: dict[int, list[dict[str, Any]]] = {oid: [] for oid in offerings}
    for a in db.scalars(select(Assignment).where(Assignment.offering_id.in_(list(offerings) or [0]))
                        .order_by(Assignment.released_at, Assignment.id)):
        s = submissions.get(a.id)
        by_course[a.offering_id].append({
            "id": a.id, "kind": a.kind, "title": a.title, "unit_no": a.unit_no, "max_marks": a.max_marks,
            "released_at": _iso(a.released_at), "due_at": _iso(a.due_at),
            "submitted_at": _iso(s.submitted_at) if s else None, "late": bool(s and s.is_late),
            "score": s.score if s else None, "graded_at": _iso(s.graded_at) if s else None,
        })
    return {"prn": student.prn,
            "courses": [{"course_code": offerings[oid].course.code, "assignments": rows}
                        for oid, rows in sorted(by_course.items(), key=lambda kv: offerings[kv[0]].course.code)]}


@router.get("/staff/{staff_id}")
def staff_record(staff_id: str, db: Db) -> dict[str, Any]:
    staff = db.scalar(select(Staff).where(func.upper(Staff.staff_id) == staff_id.strip().upper()))
    if staff is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No staff member with that ID.")
    mentor_of = list(db.scalars(select(ClassSection.code).where(ClassSection.mentor_id == staff.id)))
    teaches = [{"class_code": o.class_section.code, "course_code": o.course.code}
               for o in db.scalars(select(Offering).where(Offering.teacher_id == staff.id))]
    return {"staff_id": staff.staff_id, "full_name": staff.user.full_name, "email": staff.user.email,
            "department": staff.department, "designation": staff.designation,
            "mentor_of": sorted(mentor_of), "teaches": sorted(teaches, key=lambda t: (t["class_code"], t["course_code"]))}


@router.get("/changes")
def change_feed(db: Db, after: int = Query(0, ge=0), limit: int = Query(1000, ge=1, le=5000)) -> dict[str, Any]:
    """Append-only change feed. Store ``last_id`` and pass it as ``after`` next time."""
    rows = list(db.scalars(select(ChangeEvent).where(ChangeEvent.id > after).order_by(ChangeEvent.id).limit(limit + 1)))
    has_more = len(rows) > limit
    rows = rows[:limit]
    last_id = rows[-1].id if rows else after
    return {"events": [{"id": e.id, "kind": e.kind, "prn": e.prn, "class_code": e.class_code,
                        "course_code": e.course_code, "staff_id": e.staff_id, "at": _iso(e.created_at)} for e in rows],
            "last_id": last_id, "has_more": has_more}


class ChallengeIn(BaseModel):
    kind: str = Field(pattern="^(student|staff)$")
    identifier: str = Field(min_length=3, max_length=30)
    full_name: str = Field(min_length=2, max_length=120)
    app_name: str = Field(default="Kairos", max_length=40)


class VerifyIn(BaseModel):
    code: str = Field(min_length=4, max_length=12)


@router.post("/identity/challenges", status_code=status.HTTP_201_CREATED)
def start_challenge(data: ChallengeIn, db: Db) -> dict[str, Any]:
    """Emails a one-time code to the college address on record if the name matches the PRN / staff ID."""
    try:
        challenge = identity.start(db, data.kind, data.identifier, data.full_name, data.app_name)
    except identity.IdentityError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return {"challenge_id": challenge.id, "sent_to": identity.mask_email(challenge.sent_to),
            "expires_in_seconds": int(identity.CODE_TTL.total_seconds())}


@router.post("/identity/challenges/{challenge_id}/verify")
def verify_challenge(challenge_id: str, data: VerifyIn, db: Db) -> dict[str, Any]:
    try:
        challenge = identity.verify(db, challenge_id, data.code)
    except identity.IdentityError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    person = identity.find_person(db, challenge.kind, challenge.identifier)
    return {"kind": challenge.kind, "identifier": challenge.identifier,
            "full_name": person.full_name if person else None}
