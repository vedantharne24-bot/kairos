"""Student Information System portal: attendance, marks and results."""

from __future__ import annotations

from datetime import date
from typing import Annotated

import segno
from fastapi import APIRouter, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import func, select

from campus.config import get_settings, local_today, utcnow
from campus.models import (
    ASSESSMENT_KINDS,
    Assessment,
    AttendanceMark,
    ClassSection,
    CourseResult,
    Enrollment,
    LectureSession,
    Mark,
    SemesterResult,
    Student,
)
from campus.security import CurrentUser, Csrf, Db, FacultyUser, StudentUser, flash
from campus.services import attendance as att
from campus.services import marks as mk
from campus.web.common import mentored, redirect, render, staff_of, student_of, taught_offering, teaching

router = APIRouter(prefix="/sis")


# --- faculty -----------------------------------------------------------------------------------------
@router.get("", include_in_schema=False)
def faculty_home(request: Request, user: CurrentUser, db: Db):
    if user.role == "student":
        return redirect("/sis/me")
    if user.role == "admin":
        return redirect("/admin")
    staff = staff_of(db, user)
    cards = []
    for offering in teaching(db, staff):
        summaries = att.summaries_for_offering(db, offering)
        held = db.scalar(select(func.count(LectureSession.id)).where(LectureSession.offering_id == offering.id,
                                                                     LectureSession.closed_at.is_not(None)))
        pcts = [s.pct for s in summaries.values() if s.pct is not None]
        below = sum(1 for p in pcts if p < 75)
        cards.append({"offering": offering, "students": len(offering.enrollments), "held": held,
                      "avg": sum(pcts) / len(pcts) if pcts else None, "below": below,
                      "open": att.open_session(db, offering)})
    return render(request, "sis/faculty_home.html",
                  {"portal": "sis", "staff": staff, "cards": cards, "classes": mentored(db, staff)}, user=user)


@router.get("/offerings/{offering_id}", include_in_schema=False)
def offering_page(request: Request, offering_id: int, user: FacultyUser, db: Db, tab: str = "attendance"):
    offering = taught_offering(db, user, offering_id)
    students = att.enrolled_students(db, offering)
    summaries = att.summaries_for_offering(db, offering)
    sessions = list(db.scalars(select(LectureSession).where(LectureSession.offering_id == offering.id)
                               .order_by(LectureSession.held_on.desc(), LectureSession.id.desc())))
    present_counts = dict(db.execute(
        select(LectureSession.id, func.count()).join(LectureSession.marks)
        .where(LectureSession.offering_id == offering.id, AttendanceMark.present.is_(True))
        .group_by(LectureSession.id)).all())
    assessments = list(db.scalars(select(Assessment).where(Assessment.offering_id == offering.id)
                                  .order_by(Assessment.held_on, Assessment.id)))
    averages = {a.id: v for a, v in ((a, db.scalar(select(func.avg(Mark.marks)).where(Mark.assessment_id == a.id)))
                                     for a in assessments)}
    marks = {(m.assessment_id, m.student_id): m.marks
             for m in db.scalars(select(Mark).where(Mark.assessment_id.in_([a.id for a in assessments] or [0])))}
    return render(request, "sis/offering.html", {
        "portal": "sis", "offering": offering, "tab": tab, "students": students, "summaries": summaries,
        "sessions": sessions, "present_counts": present_counts, "assessments": assessments, "averages": averages,
        "marks": marks, "open": att.open_session(db, offering), "kinds": ASSESSMENT_KINDS,
    }, user=user)


@router.post("/offerings/{offering_id}/sessions", include_in_schema=False, dependencies=[Csrf])
def start_lecture(offering_id: int, user: FacultyUser, db: Db, topic: Annotated[str, Form()] = ""):
    offering = taught_offering(db, user, offering_id)
    session = att.start_session(db, offering, topic)
    return redirect(f"/sis/sessions/{session.id}")


def _session_for_teacher(db, user, session_id: int) -> LectureSession:
    session = db.get(LectureSession, session_id)
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lecture not found.")
    taught_offering(db, user, session.offering_id)
    return session


@router.get("/sessions/{session_id}", include_in_schema=False)
def session_page(request: Request, session_id: int, user: FacultyUser, db: Db):
    session = _session_for_teacher(db, user, session_id)
    students = att.enrolled_students(db, session.offering)
    marks = {m.student_id: m for m in session.marks}
    qr = None
    if session.is_open and session.checkin_code:
        url = f"{get_settings().public_url.rstrip('/')}/sis/checkin?code={session.checkin_code}"
        qr = segno.make(url, error="m").svg_inline(scale=5, dark="#0b2545", light=None)
    return render(request, "sis/session.html", {"portal": "sis", "session": session, "students": students,
                                                "marks": marks, "qr": qr}, user=user)


@router.get("/sessions/{session_id}/live.json", include_in_schema=False)
def session_live(session_id: int, user: FacultyUser, db: Db):
    session = _session_for_teacher(db, user, session_id)
    present = [m.student_id for m in session.marks if m.present]
    expires = int((session.code_expires_at - utcnow()).total_seconds()) if session.code_expires_at else 0
    return {"open": session.is_open, "present": present, "count": len(present),
            "code": session.checkin_code, "expires_in": max(0, expires)}


@router.post("/sessions/{session_id}/code", include_in_schema=False, dependencies=[Csrf])
def new_code(request: Request, session_id: int, user: FacultyUser, db: Db):
    session = _session_for_teacher(db, user, session_id)
    try:
        att.refresh_code(db, session)
    except att.AttendanceError as exc:
        flash(request, str(exc), "error")
    return redirect(f"/sis/sessions/{session.id}")


@router.post("/sessions/{session_id}/close", include_in_schema=False, dependencies=[Csrf])
def close_lecture(request: Request, session_id: int, user: FacultyUser, db: Db):
    session = _session_for_teacher(db, user, session_id)
    try:
        present = att.close_session(db, session)
        flash(request, f"Lecture closed: {present} present, the rest marked absent automatically.")
    except att.AttendanceError as exc:
        flash(request, str(exc), "error")
    return redirect(f"/sis/offerings/{session.offering_id}")


@router.post("/sessions/{session_id}/roster", include_in_schema=False, dependencies=[Csrf])
def save_roster(request: Request, session_id: int, user: FacultyUser, db: Db,
                present: Annotated[list[int], Form()] = []):
    session = _session_for_teacher(db, user, session_id)
    att.save_roster(db, session, set(present))
    flash(request, f"Attendance saved: {len(set(present))} present.")
    return redirect(f"/sis/offerings/{session.offering_id}")


@router.post("/offerings/{offering_id}/assessments", include_in_schema=False, dependencies=[Csrf])
def new_assessment(request: Request, offering_id: int, user: FacultyUser, db: Db, kind: Annotated[str, Form()],
                   title: Annotated[str, Form()], max_marks: Annotated[float, Form()],
                   held_on: Annotated[date, Form()]):
    offering = taught_offering(db, user, offering_id)
    try:
        assessment = mk.create_assessment(db, offering, kind, title, max_marks, held_on)
    except mk.MarksError as exc:
        flash(request, str(exc), "error")
        return redirect(f"/sis/offerings/{offering.id}?tab=marks")
    return redirect(f"/sis/assessments/{assessment.id}")


def _assessment_for_teacher(db, user, assessment_id: int) -> Assessment:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assessment not found.")
    taught_offering(db, user, assessment.offering_id)
    return assessment


@router.get("/assessments/{assessment_id}", include_in_schema=False)
def assessment_page(request: Request, assessment_id: int, user: FacultyUser, db: Db):
    assessment = _assessment_for_teacher(db, user, assessment_id)
    return render(request, "sis/assessment.html", {
        "portal": "sis", "assessment": assessment, "offering": assessment.offering,
        "students": att.enrolled_students(db, assessment.offering), "marks": mk.marks_by_student(db, assessment),
    }, user=user)


@router.post("/assessments/{assessment_id}/marks", include_in_schema=False, dependencies=[Csrf])
async def save_marks(request: Request, assessment_id: int, user: FacultyUser, db: Db):
    assessment = _assessment_for_teacher(db, user, assessment_id)
    form = await request.form()
    entries: dict[int, float | None] = {}
    problems = []
    for key, raw in form.items():
        if not key.startswith("m_"):
            continue
        try:
            has_value, value = mk.parse_mark(str(raw), assessment.max_marks)
        except mk.MarksError as exc:
            problems.append(str(exc))
            continue
        if has_value:
            entries[int(key[2:])] = value
    if problems:
        flash(request, "Nothing saved — " + problems[0], "error")
        return redirect(f"/sis/assessments/{assessment.id}")
    changed = mk.save_marks(db, assessment, entries)
    flash(request, f"Marks saved ({changed} changed). Students and connected apps see them right away.")
    return redirect(f"/sis/assessments/{assessment.id}")


@router.post("/assessments/{assessment_id}/import", include_in_schema=False, dependencies=[Csrf])
async def import_marks(request: Request, assessment_id: int, user: FacultyUser, db: Db,
                       csv_text: Annotated[str, Form()] = "", csv_file: UploadFile | None = None):
    assessment = _assessment_for_teacher(db, user, assessment_id)
    text = csv_text
    if csv_file is not None and csv_file.filename:
        text = (await csv_file.read()).decode("utf-8-sig", errors="replace")
    if not text.strip():
        flash(request, "Paste rows or choose a CSV file.", "error")
        return redirect(f"/sis/assessments/{assessment.id}")
    changed, problems = mk.import_csv(db, assessment, text)
    flash(request, f"Imported: {changed} marks changed.")
    for problem in problems[:5]:
        flash(request, problem, "error")
    return redirect(f"/sis/assessments/{assessment.id}")


@router.get("/classes/{class_id}", include_in_schema=False)
def class_page(request: Request, class_id: int, user: FacultyUser, db: Db):
    cls = db.get(ClassSection, class_id)
    if cls is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if cls.mentor_id != staff_of(db, user).id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are not the mentor of this class.")
    students = list(db.scalars(select(Student).where(Student.class_id == cls.id).order_by(Student.roll_no)))
    grid = {o.id: att.summaries_for_offering(db, o) for o in cls.offerings}
    return render(request, "sis/class.html", {"portal": "sis", "cls": cls, "students": students, "grid": grid},
                  user=user)


# --- student -----------------------------------------------------------------------------------------
@router.get("/me", include_in_schema=False)
def student_home(request: Request, user: StudentUser, db: Db):
    student = student_of(db, user)
    sessions = att.student_sessions(db, student)
    marks: dict[int, list[tuple[Assessment, float | None]]] = {}
    for mark in db.scalars(select(Mark).where(Mark.student_id == student.id)):
        marks.setdefault(mark.assessment.offering_id, []).append((mark.assessment, mark.marks))
    courses = []
    for enrollment in db.scalars(select(Enrollment).where(Enrollment.student_id == student.id)):
        lectures = sessions.get(enrollment.offering_id, [])
        attended = sum(1 for _, p in lectures if p)
        courses.append({"offering": enrollment.offering, "attended": attended, "held": len(lectures),
                        "pct": attended / len(lectures) * 100 if lectures else None,
                        "recent": list(reversed(lectures[-8:])),
                        "marks": sorted(marks.get(enrollment.offering_id, []), key=lambda m: m[0].held_on)})
    courses.sort(key=lambda c: c["offering"].course.code)
    return render(request, "sis/student_home.html", {
        "portal": "sis", "student": student, "courses": courses,
        "results": list(db.scalars(select(SemesterResult).where(SemesterResult.student_id == student.id)
                                   .order_by(SemesterResult.semester))),
        "course_results": list(db.scalars(select(CourseResult).where(CourseResult.student_id == student.id)
                                          .order_by(CourseResult.semester, CourseResult.course_code))),
    }, user=user)


@router.get("/checkin", include_in_schema=False)
def checkin_page(request: Request, user: StudentUser, code: str = ""):
    return render(request, "sis/checkin.html", {"portal": "sis", "code": code}, user=user)


@router.post("/checkin", include_in_schema=False, dependencies=[Csrf])
def checkin(request: Request, user: StudentUser, db: Db, code: Annotated[str, Form()]):
    student = student_of(db, user)
    try:
        session = att.check_in(db, student, code)
    except att.AttendanceError as exc:
        flash(request, str(exc), "error")
        return render(request, "sis/checkin.html", {"portal": "sis", "code": code}, user=user, status_code=400)
    flash(request, f"You're marked present for {session.offering.course.name} ({local_today():%d %b}).")
    return redirect("/sis/me")
