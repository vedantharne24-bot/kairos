"""Internal assessments and marks: grid entry and spreadsheet (CSV) import matched by PRN."""

from __future__ import annotations

import csv
import io
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from campus import changes
from campus.config import local_today
from campus.models import ASSESSMENT_KINDS, Assessment, Mark, Offering, Student
from campus.services.attendance import enrolled_students

ABSENT_TOKENS = {"ab", "abs", "absent", "a"}


class MarksError(ValueError):
    pass


def create_assessment(db: Session, offering: Offering, kind: str, title: str, max_marks: float,
                      held_on: date) -> Assessment:
    if kind not in ASSESSMENT_KINDS:
        raise MarksError("Choose a valid assessment type.")
    if kind == "lab" and not offering.course.has_lab:
        raise MarksError(f"{offering.course.name} has no lab component.")
    if not 0 < max_marks <= 200:
        raise MarksError("Maximum marks must be between 1 and 200.")
    if held_on > local_today():
        raise MarksError("The assessment date cannot be in the future.")
    title = title.strip()[:80]
    if not title:
        raise MarksError("Give the assessment a title.")
    assessment = Assessment(offering_id=offering.id, kind=kind, title=title, max_marks=max_marks, held_on=held_on)
    db.add(assessment)
    db.commit()
    return assessment


def parse_mark(raw: str, max_marks: float) -> tuple[bool, float | None]:
    """Returns (has_value, marks). Blank = no entry yet; AB = absent."""
    text = raw.strip()
    if not text:
        return False, None
    if text.lower() in ABSENT_TOKENS:
        return True, None
    try:
        value = float(text)
    except ValueError as exc:
        raise MarksError(f"'{text}' is not a number (use AB for absent).") from exc
    if not 0 <= value <= max_marks:
        raise MarksError(f"{value:g} is outside 0–{max_marks:g}.")
    return True, value


def save_marks(db: Session, assessment: Assessment, entries: dict[int, float | None]) -> int:
    """Upsert marks for the given student ids. Returns how many changed."""
    students = {s.id: s for s in enrolled_students(db, assessment.offering)}
    existing = {m.student_id: m for m in assessment.marks}
    changed: list[Student] = []
    for student_id, value in entries.items():
        if student_id not in students:
            continue
        mark = existing.get(student_id)
        if mark is None:
            db.add(Mark(assessment_id=assessment.id, student_id=student_id, marks=value))
            changed.append(students[student_id])
        elif mark.marks != value:
            mark.marks = value
            changed.append(students[student_id])
    if changed:
        changes.emit_for_offering(db, "marks", assessment.offering, changed)
    db.commit()
    if changed:
        changes.notify()
    return len(changed)


def import_csv(db: Session, assessment: Assessment, text: str) -> tuple[int, list[str]]:
    """Rows of ``PRN,marks`` (a header row is optional). Returns (changed, problems)."""
    by_prn = {s.prn.upper(): s.id for s in enrolled_students(db, assessment.offering)}
    entries: dict[int, float | None] = {}
    problems: list[str] = []
    for line_no, row in enumerate(csv.reader(io.StringIO(text.strip())), start=1):
        if not row or not any(cell.strip() for cell in row):
            continue
        if len(row) < 2:
            problems.append(f"Line {line_no}: expected PRN and marks.")
            continue
        prn, raw = row[0].strip().upper(), row[1]
        if line_no == 1 and prn in {"PRN", "PRN NO", "PRN_NO"}:
            continue
        if prn not in by_prn:
            problems.append(f"Line {line_no}: PRN {prn} is not enrolled in this course.")
            continue
        try:
            has_value, value = parse_mark(raw, assessment.max_marks)
        except MarksError as exc:
            problems.append(f"Line {line_no}: {exc}")
            continue
        if has_value:
            entries[by_prn[prn]] = value
    return save_marks(db, assessment, entries), problems


def marks_by_student(db: Session, assessment: Assessment) -> dict[int, Mark]:
    return {m.student_id: m for m in db.scalars(select(Mark).where(Mark.assessment_id == assessment.id))}
