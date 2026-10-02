"""Builds model features from a student's stored academic data, as of a given date.

All records are fetched with one query per table (no N+1), then aggregated in Python.
The ``as_of`` date lets the same code replay history (used by the demo seed) and lets
predictions be reproduced from the snapshot stored with each run.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    AcademicRecord,
    AssignmentRecord,
    AttendanceRecord,
    PreviousPerformance,
    StudentProfile,
    StudentSubject,
    StudyRecord,
    Subject,
)
from app.models.enums import AssessmentComponent
from kairos_ml.features import completeness

STUDY_WINDOW_DAYS = 14
# Teaching usually stops about a week before the end-semester exam.
TEACHING_STOPS_DAYS_BEFORE_EXAM = 7


@dataclass
class SubjectContext:
    student_subject: StudentSubject
    subject: Subject
    features: dict[str, Any]
    exam_date: date | None = None
    days_to_exam: int | None = None
    attendance: tuple[int, int] | None = None  # (attended, held)
    assignments: tuple[int, int] | None = None  # (completed, total)
    assessments: list[dict[str, Any]] = field(default_factory=list)
    study_source: str | None = None  # "log" | "log+estimate" | "estimate" | None
    study_minutes_last_7d: int = 0
    study_minutes_prev_21d: int = 0
    has_study_logs: bool = False
    remaining_lectures: int | None = None
    completeness: float = 0.0

    @property
    def pending_assignments(self) -> int:
        if self.assignments is None:
            return 0
        return max(0, self.assignments[1] - self.assignments[0])

    def snapshot(self) -> dict[str, Any]:
        """JSON-serialisable record of inputs and context stored with each prediction."""
        return {
            **self.features,
            "_attendance": list(self.attendance) if self.attendance else None,
            "_assignments": list(self.assignments) if self.assignments else None,
            "_assessments": len(self.assessments),
            "_study_source": self.study_source,
            "_study_minutes_last_7d": self.study_minutes_last_7d,
            "_study_minutes_prev_21d": self.study_minutes_prev_21d,
            "_has_study_logs": self.has_study_logs,
            "_pending_assignments": self.pending_assignments,
            "_days_to_exam": self.days_to_exam,
            "_remaining_lectures": self.remaining_lectures,
        }


def previous_semester_pct(record: PreviousPerformance | None) -> float | None:
    if record is None:
        return None
    if record.percentage is not None:
        return float(record.percentage)
    if record.sgpa is not None:
        # Widely used SPPU conversion: percentage = (CGPA - 0.75) x 10.
        return round(max(0.0, min(100.0, (record.sgpa - 0.75) * 10)), 1)
    return None


def _pct(numerator: float, denominator: float) -> float | None:
    return None if denominator <= 0 else round(numerator / denominator * 100, 2)


def build_contexts(db: Session, student: StudentProfile, as_of: date) -> list[SubjectContext]:
    enrolments = list(db.scalars(
        select(StudentSubject)
        .where(StudentSubject.student_id == student.id, StudentSubject.is_active.is_(True))
        .options(joinedload(StudentSubject.subject), joinedload(StudentSubject.class_subject))
        .order_by(StudentSubject.id)
    ))
    if not enrolments:
        return []
    ids = [e.id for e in enrolments]

    assessments: dict[int, list[AcademicRecord]] = defaultdict(list)
    for record in db.scalars(
        select(AcademicRecord)
        .where(AcademicRecord.student_subject_id.in_(ids), AcademicRecord.assessed_on <= as_of)
        .order_by(AcademicRecord.assessed_on, AcademicRecord.id)
    ):
        assessments[record.student_subject_id].append(record)

    latest_attendance: dict[int, AttendanceRecord] = {}
    for record in db.scalars(
        select(AttendanceRecord)
        .where(AttendanceRecord.student_subject_id.in_(ids), AttendanceRecord.recorded_on <= as_of)
        .order_by(AttendanceRecord.recorded_on, AttendanceRecord.id)
    ):
        latest_attendance[record.student_subject_id] = record

    latest_assignments: dict[int, AssignmentRecord] = {}
    for record in db.scalars(
        select(AssignmentRecord)
        .where(AssignmentRecord.student_subject_id.in_(ids), AssignmentRecord.recorded_on <= as_of)
        .order_by(AssignmentRecord.recorded_on, AssignmentRecord.id)
    ):
        latest_assignments[record.student_subject_id] = record

    first_log: dict[int, date] = dict(db.execute(
        select(StudyRecord.student_subject_id, func.min(StudyRecord.studied_on))
        .where(StudyRecord.student_subject_id.in_(ids), StudyRecord.studied_on <= as_of)
        .group_by(StudyRecord.student_subject_id)
    ).all())
    recent_logs: dict[int, list[tuple[date, int]]] = defaultdict(list)
    for ss_id, studied_on, minutes in db.execute(
        select(StudyRecord.student_subject_id, StudyRecord.studied_on, StudyRecord.minutes)
        .where(StudyRecord.student_subject_id.in_(ids), StudyRecord.studied_on <= as_of,
               StudyRecord.studied_on > as_of - timedelta(days=28))
    ):
        recent_logs[ss_id].append((studied_on, minutes))

    previous_query = select(PreviousPerformance).where(PreviousPerformance.student_id == student.id)
    if student.semester:
        previous_query = previous_query.where(PreviousPerformance.semester < student.semester)
    previous = db.scalars(previous_query.order_by(PreviousPerformance.semester.desc())).first()
    previous_pct = previous_semester_pct(previous)

    contexts = []
    for enrolment in enrolments:
        subject = enrolment.subject
        ctx = SubjectContext(student_subject=enrolment, subject=subject, features={})

        theory = [r for r in assessments[enrolment.id] if r.component != AssessmentComponent.LAB]
        lab = [r for r in assessments[enrolment.id] if r.component == AssessmentComponent.LAB]
        internal_pct = _pct(sum(r.marks_obtained for r in theory), sum(r.max_marks for r in theory))
        trend = None
        if len(theory) >= 2:
            trend = round(theory[-1].marks_obtained / theory[-1].max_marks * 100
                          - theory[0].marks_obtained / theory[0].max_marks * 100, 2)
        lab_pct = _pct(sum(r.marks_obtained for r in lab), sum(r.max_marks for r in lab))
        ctx.assessments = [
            {"title": r.title, "component": r.component.value, "pct": round(r.marks_obtained / r.max_marks * 100, 1),
             "assessed_on": r.assessed_on.isoformat()}
            for r in assessments[enrolment.id]
        ]

        attendance_pct = None
        if (att := latest_attendance.get(enrolment.id)) is not None:
            ctx.attendance = (att.lectures_attended, att.lectures_held)
            attendance_pct = _pct(att.lectures_attended, att.lectures_held)

        assignment_pct = None
        if (asg := latest_assignments.get(enrolment.id)) is not None:
            ctx.assignments = (asg.completed_assignments, asg.total_assignments)
            assignment_pct = _pct(asg.completed_assignments, asg.total_assignments)

        ctx.study_source, study_hours = _study_hours(
            first_log.get(enrolment.id), recent_logs[enrolment.id], enrolment.self_reported_weekly_hours, as_of
        )
        ctx.has_study_logs = enrolment.id in first_log
        logs = recent_logs[enrolment.id]
        ctx.study_minutes_last_7d = sum(m for d, m in logs if d > as_of - timedelta(days=7))
        ctx.study_minutes_prev_21d = sum(m for d, m in logs if d <= as_of - timedelta(days=7))

        if enrolment.class_subject is not None:
            ctx.exam_date = enrolment.class_subject.exam_date
        if ctx.exam_date is not None:
            ctx.days_to_exam = (ctx.exam_date - as_of).days
            teaching_days = max(0, ctx.days_to_exam - TEACHING_STOPS_DAYS_BEFORE_EXAM)
            remaining = round(teaching_days / 7 * subject.lectures_per_week)
            planned = enrolment.class_subject.planned_lectures if enrolment.class_subject else None
            if planned and ctx.attendance:
                remaining = min(remaining, max(0, planned - ctx.attendance[1]))
            ctx.remaining_lectures = int(remaining)

        ctx.features = {
            "internal_pct": internal_pct,
            "internal_trend": trend,
            "attendance_pct": attendance_pct,
            "assignment_completion_pct": assignment_pct,
            "study_hours_per_week": study_hours,
            "previous_sem_pct": previous_pct,
            "prerequisite_pct": enrolment.prerequisite_pct,
            "lab_pct": lab_pct if subject.has_lab else None,
            "subject_category": subject.category.value,
        }
        ctx.completeness = completeness(ctx.features)
        contexts.append(ctx)
    return contexts


def _study_hours(
    first_log_date: date | None, logs: list[tuple[date, int]], estimate: float | None, as_of: date
) -> tuple[str | None, float | None]:
    """Weekly study hours over the last 14 days.

    Logged sessions are used for the days the student has been logging; earlier days in the
    window fall back to their self-reported weekly estimate. This avoids a newly-started log
    (one session so far) being read as a collapse in study time.
    """
    if first_log_date is None:
        return ("estimate", round(estimate, 2)) if estimate is not None else (None, None)
    window_start = as_of - timedelta(days=STUDY_WINDOW_DAYS - 1)
    logged_minutes = sum(m for d, m in logs if d >= window_start)
    covered = min(STUDY_WINDOW_DAYS, (as_of - max(first_log_date, window_start)).days + 1)
    uncovered = STUDY_WINDOW_DAYS - covered
    if estimate is not None:
        hours = (logged_minutes / 60 + estimate * uncovered / 7) / (STUDY_WINDOW_DAYS / 7)
        return ("log" if uncovered == 0 else "log+estimate"), round(hours, 2)
    return "log", round(logged_minutes / 60 / (max(7, covered) / 7), 2)
