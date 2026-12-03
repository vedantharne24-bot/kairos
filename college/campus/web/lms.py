"""Assignment Portal: teachers post work and grade it; students submit online or take auto-graded quizzes."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select

from campus.config import from_local, get_settings, local_now, to_local, utcnow
from campus.models import Assignment, Enrollment, Submission
from campus.security import CurrentUser, Csrf, Db, FacultyUser, StudentUser, flash
from campus.services import coursework as cw
from campus.web.common import redirect, render, staff_of, student_of, taught_offering, teaching

router = APIRouter(prefix="/lms")


# --- faculty -----------------------------------------------------------------------------------------
@router.get("", include_in_schema=False)
def faculty_home(request: Request, user: CurrentUser, db: Db):
    if user.role == "student":
        return redirect("/lms/me")
    if user.role == "admin":
        return redirect("/admin")
    cards = []
    for offering in teaching(db, staff_of(db, user)):
        assignments = cw.assignments_for_offering(db, offering)
        to_grade = sum(1 for a in assignments for s in a.submissions if s.graded_at is None)
        cards.append({"offering": offering, "assignments": len(assignments), "to_grade": to_grade,
                      "students": len(offering.enrollments)})
    return render(request, "lms/faculty_home.html", {"portal": "lms", "cards": cards}, user=user)


@router.get("/offerings/{offering_id}", include_in_schema=False)
def offering_page(request: Request, offering_id: int, user: FacultyUser, db: Db):
    offering = taught_offering(db, user, offering_id)
    rows = []
    for a in cw.assignments_for_offering(db, offering):
        rows.append({"a": a, "submitted": len(a.submissions), "graded": sum(1 for s in a.submissions if s.graded_at),
                     "late": sum(1 for s in a.submissions if s.is_late)})
    return render(request, "lms/offering.html", {"portal": "lms", "offering": offering, "rows": rows,
                                                 "students": len(offering.enrollments)}, user=user)


@router.get("/offerings/{offering_id}/new", include_in_schema=False)
def new_assignment_page(request: Request, offering_id: int, user: FacultyUser, db: Db):
    offering = taught_offering(db, user, offering_id)
    default_due = (local_now() + timedelta(days=7)).replace(hour=23, minute=59, second=0, microsecond=0)
    return render(request, "lms/new_assignment.html", {"portal": "lms", "offering": offering,
                                                       "default_due": default_due.strftime("%Y-%m-%dT%H:%M")},
                  user=user)


@router.post("/offerings/{offering_id}/assignments", include_in_schema=False, dependencies=[Csrf])
async def create_assignment(request: Request, offering_id: int, user: FacultyUser, db: Db):
    offering = taught_offering(db, user, offering_id)
    form = await request.form()
    kind = str(form.get("kind", "submission"))
    questions: list[cw.QuestionIn] = []
    if kind == "quiz":
        for i in range(50):
            prompt = str(form.get(f"q{i}_prompt", "")).strip()
            if not prompt:
                continue
            options = [str(form.get(f"q{i}_o{j}", "")) for j in range(4)]
            correct = form.get(f"q{i}_correct")
            questions.append(cw.QuestionIn(prompt, options, int(correct) if correct not in (None, "") else -1))
    try:
        due_local = datetime.fromisoformat(str(form.get("due_at", "")))
        unit = str(form.get("unit_no", ""))
        assignment = cw.create_assignment(
            db, offering, kind=kind, title=str(form.get("title", "")), instructions=str(form.get("instructions", "")),
            unit_no=int(unit) if unit else None, max_marks=float(str(form.get("max_marks", "10")) or 10),
            due_at=from_local(due_local), questions=questions)
    except ValueError as exc:  # includes CourseworkError and bad numbers/dates
        message = str(exc) if isinstance(exc, cw.CourseworkError) else "Check the due date and marks."
        flash(request, message, "error")
        return redirect(f"/lms/offerings/{offering.id}/new")
    flash(request, f"“{assignment.title}” published to {len(offering.enrollments)} students.")
    return redirect(f"/lms/assignments/{assignment.id}")


def _assignment_for_teacher(db, user, assignment_id: int) -> Assignment:
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment not found.")
    taught_offering(db, user, assignment.offering_id)
    return assignment


@router.get("/assignments/{assignment_id}", include_in_schema=False)
def assignment_page(request: Request, assignment_id: int, user: FacultyUser, db: Db):
    assignment = _assignment_for_teacher(db, user, assignment_id)
    submissions = {s.student_id: s for s in assignment.submissions}
    students = cw.enrolled_students(db, assignment.offering)
    return render(request, "lms/assignment_faculty.html", {"portal": "lms", "a": assignment, "students": students,
                                                           "subs": submissions}, user=user)


@router.post("/assignments/{assignment_id}/grades", include_in_schema=False, dependencies=[Csrf])
async def save_grades(request: Request, assignment_id: int, user: FacultyUser, db: Db):
    assignment = _assignment_for_teacher(db, user, assignment_id)
    form = await request.form()
    grades: dict[int, tuple[float | None, str]] = {}
    try:
        for s in assignment.submissions:
            raw = str(form.get(f"score_{s.id}", "")).strip()
            if f"score_{s.id}" in form:
                grades[s.id] = (float(raw) if raw else None, str(form.get(f"feedback_{s.id}", "")))
        changed = cw.grade(db, assignment, grades)
    except ValueError as exc:
        flash(request, str(exc) if isinstance(exc, cw.CourseworkError) else "Scores must be numbers.", "error")
        return redirect(f"/lms/assignments/{assignment.id}")
    flash(request, f"Grades saved ({changed} changed).")
    return redirect(f"/lms/assignments/{assignment.id}")


@router.get("/submissions/{submission_id}/file", include_in_schema=False)
def download(submission_id: int, user: CurrentUser, db: Db):
    submission = db.get(Submission, submission_id)
    if submission is None or not submission.stored_file:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No file attached.")
    if user.role == "student":
        if submission.student_id != student_of(db, user).id:
            raise HTTPException(status.HTTP_403_FORBIDDEN)
    else:
        taught_offering(db, user, submission.assignment.offering_id)
    path = get_settings().upload_dir / submission.stored_file
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The file is no longer available.")
    return FileResponse(path, filename=submission.file_name or path.name)


# --- student -----------------------------------------------------------------------------------------
def _status(a: Assignment, s: Submission | None, now: datetime) -> str:
    if s is not None:
        return "graded" if s.graded_at else "submitted"
    return "overdue" if now > a.due_at else "due"


@router.get("/me", include_in_schema=False)
def student_home(request: Request, user: StudentUser, db: Db):
    student = student_of(db, user)
    offering_ids = [e.offering_id for e in db.scalars(select(Enrollment).where(Enrollment.student_id == student.id))]
    subs = {s.assignment_id: s for s in db.scalars(select(Submission).where(Submission.student_id == student.id))}
    now = utcnow()
    groups: dict[str, list[dict]] = {"due": [], "overdue": [], "submitted": [], "graded": []}
    for a in db.scalars(select(Assignment).where(Assignment.offering_id.in_(offering_ids or [0]))
                        .order_by(Assignment.due_at)):
        s = subs.get(a.id)
        groups[_status(a, s, now)].append({"a": a, "s": s})
    groups["graded"].reverse()
    groups["submitted"].reverse()
    return render(request, "lms/student_home.html", {"portal": "lms", "student": student, "groups": groups},
                  user=user)


def _assignment_for_student(db, user, assignment_id: int):
    student = student_of(db, user)
    assignment = db.get(Assignment, assignment_id)
    if assignment is None or not cw.is_enrolled(db, student, assignment.offering_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment not found.")
    return student, assignment


@router.get("/work/{assignment_id}", include_in_schema=False)
def work_page(request: Request, assignment_id: int, user: StudentUser, db: Db):
    student, assignment = _assignment_for_student(db, user, assignment_id)
    submission = cw.submission_for(db, assignment, student)
    return render(request, "lms/assignment_student.html", {
        "portal": "lms", "a": assignment, "s": submission, "closed": utcnow() > assignment.due_at,
        "due_local": to_local(assignment.due_at)}, user=user)


@router.post("/work/{assignment_id}/submit", include_in_schema=False, dependencies=[Csrf])
async def submit(request: Request, assignment_id: int, user: StudentUser, db: Db,
                 text_answer: Annotated[str, Form()] = "", upload: UploadFile | None = None):
    student, assignment = _assignment_for_student(db, user, assignment_id)
    file_bytes = await upload.read() if upload is not None and upload.filename else None
    try:
        submission = cw.submit_work(db, assignment, student, text_answer,
                                    upload.filename if file_bytes else None, file_bytes)
    except cw.CourseworkError as exc:
        flash(request, str(exc), "error")
        return redirect(f"/lms/work/{assignment.id}")
    flash(request, "Submitted late — your teacher can still grade it." if submission.is_late else "Submitted on time.")
    return redirect(f"/lms/work/{assignment.id}")


@router.post("/work/{assignment_id}/quiz", include_in_schema=False, dependencies=[Csrf])
async def take_quiz(request: Request, assignment_id: int, user: StudentUser, db: Db):
    student, assignment = _assignment_for_student(db, user, assignment_id)
    form = await request.form()
    answers: list[int | None] = []
    for q in assignment.questions:
        raw = form.get(f"q{q.position}")
        answers.append(int(raw) if raw not in (None, "") else None)
    try:
        submission = cw.submit_quiz(db, assignment, student, answers)
    except cw.CourseworkError as exc:
        flash(request, str(exc), "error")
        return redirect(f"/lms/work/{assignment.id}")
    flash(request, f"Quiz submitted — score {submission.score:g}/{assignment.max_marks:g}.")
    return redirect(f"/lms/work/{assignment.id}")
