"""Assignment Portal: assignments, online submissions, auto-graded quizzes and teacher grading."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from campus import changes
from campus.config import get_settings, utcnow
from campus.models import Assignment, Enrollment, Offering, QuizQuestion, Student, Submission
from campus.services.attendance import enrolled_students

ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx", ".txt", ".zip", ".png", ".jpg", ".jpeg", ".py", ".c", ".cpp",
                      ".java", ".sql", ".ipynb", ".pptx"}


class CourseworkError(ValueError):
    pass


@dataclass
class QuestionIn:
    prompt: str
    options: list[str]
    correct_index: int


def create_assignment(db: Session, offering: Offering, *, kind: str, title: str, instructions: str,
                      unit_no: int | None, max_marks: float, due_at: datetime,
                      questions: list[QuestionIn] | None = None, released_at: datetime | None = None,
                      notify: bool = True) -> Assignment:
    """``due_at`` / ``released_at`` are naive UTC."""
    title = title.strip()[:120]
    if not title:
        raise CourseworkError("Give the assignment a title.")
    if kind not in ("submission", "quiz"):
        raise CourseworkError("Choose a valid assignment type.")
    if not 0 < max_marks <= 100:
        raise CourseworkError("Maximum marks must be between 1 and 100.")
    released_at = released_at or utcnow()
    if due_at <= released_at:
        raise CourseworkError("The due date must be in the future.")
    unit_numbers = {u.unit_no for u in offering.course.units}
    if unit_no is not None and unit_no not in unit_numbers:
        raise CourseworkError("Choose a unit from the syllabus.")
    assignment = Assignment(offering_id=offering.id, kind=kind, title=title, instructions=instructions.strip(),
                            unit_no=unit_no, max_marks=max_marks, released_at=released_at, due_at=due_at)
    if kind == "quiz":
        questions = [q for q in (questions or []) if q.prompt.strip()]
        if not questions:
            raise CourseworkError("Add at least one question to the quiz.")
        for i, q in enumerate(questions):
            options = [o.strip() for o in q.options if o.strip()]
            if len(options) < 2:
                raise CourseworkError(f"Question {i + 1} needs at least two options.")
            if not 0 <= q.correct_index < len(options):
                raise CourseworkError(f"Mark the correct option for question {i + 1}.")
            assignment.questions.append(QuizQuestion(position=i, prompt=q.prompt.strip(), options=options,
                                                     correct_index=q.correct_index))
    db.add(assignment)
    db.flush()
    changes.emit_for_offering(db, "coursework", offering)  # every student's "given so far" count changed
    db.commit()
    if notify:
        changes.notify()
    return assignment


def is_enrolled(db: Session, student: Student, offering_id: int) -> bool:
    return bool(db.scalar(select(Enrollment.id).where(Enrollment.student_id == student.id,
                                                      Enrollment.offering_id == offering_id)))


def submission_for(db: Session, assignment: Assignment, student: Student) -> Submission | None:
    return db.scalar(select(Submission).where(Submission.assignment_id == assignment.id,
                                              Submission.student_id == student.id))


def _safe_name(name: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).name)[:120]
    return stem or "upload"


def submit_work(db: Session, assignment: Assignment, student: Student, text_answer: str,
                file_name: str | None, file_bytes: bytes | None) -> Submission:
    if assignment.kind != "submission":
        raise CourseworkError("This is a quiz — answer the questions instead.")
    if not is_enrolled(db, student, assignment.offering_id):
        raise CourseworkError("You are not enrolled in this course.")
    existing = submission_for(db, assignment, student)
    if existing is not None and existing.graded_at is not None:
        raise CourseworkError("This submission has already been graded.")
    text_answer = text_answer.strip()
    if not text_answer and not file_bytes:
        raise CourseworkError("Write an answer or attach a file.")
    stored = None
    if file_bytes:
        settings = get_settings()
        if len(file_bytes) > settings.max_upload_mb * 1024 * 1024:
            raise CourseworkError(f"Files can be at most {settings.max_upload_mb} MB.")
        safe = _safe_name(file_name or "upload")
        if Path(safe).suffix.lower() not in ALLOWED_EXTENSIONS:
            raise CourseworkError("That file type is not accepted.")
        folder = settings.upload_dir / str(assignment.id)
        folder.mkdir(parents=True, exist_ok=True)
        stored = f"{assignment.id}/{uuid.uuid4().hex[:12]}_{safe}"
        (settings.upload_dir / stored).write_bytes(file_bytes)
        file_name = safe
    if existing is None:
        existing = Submission(assignment_id=assignment.id, student_id=student.id)
        db.add(existing)
    existing.submitted_at, existing.text_answer = utcnow(), text_answer
    if stored:
        existing.file_name, existing.stored_file = file_name, stored
    changes.emit_for_student(db, "coursework", student, assignment.offering)
    db.commit()
    changes.notify()
    return existing


def submit_quiz(db: Session, assignment: Assignment, student: Student, answers: list[int | None]) -> Submission:
    if assignment.kind != "quiz":
        raise CourseworkError("This assignment is not a quiz.")
    if not is_enrolled(db, student, assignment.offering_id):
        raise CourseworkError("You are not enrolled in this course.")
    if submission_for(db, assignment, student) is not None:
        raise CourseworkError("You have already attempted this quiz.")
    if utcnow() > assignment.due_at:
        raise CourseworkError("This quiz has closed.")
    questions = assignment.questions
    answers = (answers + [None] * len(questions))[:len(questions)]
    correct = sum(1 for q, a in zip(questions, answers) if a == q.correct_index)
    score = round(correct / len(questions) * assignment.max_marks, 2)
    submission = Submission(assignment_id=assignment.id, student_id=student.id,
                            answers=[a if a is not None else -1 for a in answers], score=score,
                            graded_at=utcnow(), auto_graded=True,
                            feedback=f"Auto-graded: {correct} of {len(questions)} correct.")
    db.add(submission)
    changes.emit_for_student(db, "coursework", student, assignment.offering)
    db.commit()
    changes.notify()
    return submission


def grade(db: Session, assignment: Assignment, grades: dict[int, tuple[float | None, str]]) -> int:
    """``grades`` maps submission id -> (score or None to leave ungraded, feedback). Returns how many changed."""
    by_id = {s.id: s for s in assignment.submissions}
    changed: list[Submission] = []
    for submission_id, (score, feedback) in grades.items():
        submission = by_id.get(submission_id)
        if submission is None or submission.auto_graded:
            continue
        if score is not None and not 0 <= score <= assignment.max_marks:
            raise CourseworkError(f"Scores must be between 0 and {assignment.max_marks:g}.")
        if score != submission.score or feedback.strip() != submission.feedback:
            submission.score, submission.feedback = score, feedback.strip()
            submission.graded_at = utcnow() if score is not None else None
            changed.append(submission)
    for submission in changed:
        changes.emit_for_student(db, "coursework", submission.student, assignment.offering)
    db.commit()
    if changed:
        changes.notify()
    return len(changed)


def assignments_for_offering(db: Session, offering: Offering) -> list[Assignment]:
    return list(db.scalars(select(Assignment).where(Assignment.offering_id == offering.id)
                           .order_by(Assignment.due_at.desc())))


def roster_size(db: Session, offering: Offering) -> int:
    return len(enrolled_students(db, offering))
