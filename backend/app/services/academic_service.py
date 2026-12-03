"""Academic data management (marks, attendance, assignments, study logs, topics, history).

Every function receives the authenticated student and checks ownership of the target rows, so a
student can never read or modify another student's records.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ConflictError, DomainValidationError, NotFoundError
from app.core.time import local_today
from app.ml.feature_builder import build_contexts
from app.models import (
    AcademicRecord,
    AssignmentRecord,
    AttendanceRecord,
    ClassSubject,
    ExamResult,
    PreviousPerformance,
    StudentProfile,
    StudentSubject,
    StudyRecord,
    Subject,
    Topic,
    TopicRating,
)
from app.models.enums import AssessmentComponent, StudySource

DAILY_STUDY_LIMIT_MINUTES = 960
COLLEGE_MANAGED = ("This comes from your college records and updates automatically, so it can't be edited here. "
                   "If something looks wrong, ask your teacher to correct it in the college system.")


def ensure_editable(student: StudentProfile) -> None:
    """Marks, attendance, coursework, enrolment and results of a linked student belong to the college."""
    if student.prn is not None:
        raise ConflictError(COLLEGE_MANAGED, details={"managed_by": "college"})


def enrolment(db: Session, student: StudentProfile, subject_id: int, active_only: bool = True) -> StudentSubject:
    query = select(StudentSubject).where(StudentSubject.student_id == student.id, StudentSubject.subject_id == subject_id)
    if active_only:
        query = query.where(StudentSubject.is_active.is_(True))
    row = db.scalar(query)
    if row is None:
        raise NotFoundError("You are not enrolled in that subject.")
    return row


def _not_future(day: date, field: str) -> None:
    if day > local_today():
        raise DomainValidationError("Dates cannot be in the future.", details=[{"field": field, "message": "Future date"}])


def subjects_overview(db: Session, student: StudentProfile) -> list[dict[str, Any]]:
    contexts = {c.subject.id: c for c in build_contexts(db, student, local_today())}
    enrolments = list(db.scalars(select(StudentSubject).where(StudentSubject.student_id == student.id,
                                                              StudentSubject.is_active.is_(True))
                                 .options(selectinload(StudentSubject.subject).selectinload(Subject.topics),
                                          selectinload(StudentSubject.class_subject))
                                 .order_by(StudentSubject.id)))
    ratings = {topic_id: (confidence, source) for topic_id, confidence, source in db.execute(
        select(TopicRating.topic_id, TopicRating.confidence, TopicRating.source).where(TopicRating.student_id == student.id))}
    ids = [e.id for e in enrolments]
    counts = {
        "assessments": dict(db.execute(select(AcademicRecord.student_subject_id, func.count())
                                       .where(AcademicRecord.student_subject_id.in_(ids or [0]))
                                       .group_by(AcademicRecord.student_subject_id)).all()),
        "study_logs": dict(db.execute(select(StudyRecord.student_subject_id, func.count())
                                      .where(StudyRecord.student_subject_id.in_(ids or [0]))
                                      .group_by(StudyRecord.student_subject_id)).all()),
    }
    result = []
    for e in enrolments:
        ctx = contexts.get(e.subject_id)
        subject = e.subject
        result.append({
            "subject": {"id": subject.id, "code": subject.code, "name": subject.name, "category": subject.category.value,
                        "credits": subject.credits, "has_lab": subject.has_lab, "internal_max": subject.internal_max,
                        "lab_max": subject.lab_max, "lectures_per_week": subject.lectures_per_week},
            "exam_date": e.class_subject.exam_date if e.class_subject else None,
            "planned_lectures": e.class_subject.planned_lectures if e.class_subject else None,
            "self_reported_weekly_hours": e.self_reported_weekly_hours,
            "prerequisite_pct": e.prerequisite_pct,
            "features": ctx.features if ctx else {},
            "attendance": {"attended": ctx.attendance[0], "held": ctx.attendance[1]} if ctx and ctx.attendance else None,
            "assignments": {"completed": ctx.assignments[0], "total": ctx.assignments[1]} if ctx and ctx.assignments else None,
            "assessments": ctx.assessments if ctx else [],
            "study_source": ctx.study_source if ctx else None,
            "study_minutes_last_7d": ctx.study_minutes_last_7d if ctx else 0,
            "completeness": ctx.completeness if ctx else 0.0,
            "counts": {k: v.get(e.id, 0) for k, v in counts.items()},
            "topics": [{"id": t.id, "name": t.name, "unit_no": t.unit_no, "weightage_pct": t.weightage_pct,
                        "confidence": ratings.get(t.id, (None, None))[0],
                        "confidence_source": ratings.get(t.id, (None, None))[1]} for t in subject.topics],
            "source": e.source,
        })
    return result


def available_subjects(db: Session, student: StudentProfile) -> list[dict[str, Any]]:
    """Curriculum subjects of the student's class with enrolment status (for adding electives)."""
    if student.class_section_id is None:
        return []
    enrolled = {ss.subject_id: ss.is_active for ss in student.subjects}
    rows = db.scalars(select(ClassSubject).where(ClassSubject.class_section_id == student.class_section_id)
                      .order_by(ClassSubject.is_elective, ClassSubject.id))
    return [{"subject_id": cs.subject_id, "code": cs.subject.code, "name": cs.subject.name,
             "category": cs.subject.category.value, "credits": cs.subject.credits, "has_lab": cs.subject.has_lab,
             "is_elective": cs.is_elective, "exam_date": cs.exam_date, "enrolled": enrolled.get(cs.subject_id, False)}
            for cs in rows]


def set_enrolment(db: Session, student: StudentProfile, subject_id: int, active: bool) -> None:
    ensure_editable(student)
    cs = db.scalar(select(ClassSubject).where(ClassSubject.class_section_id == student.class_section_id,
                                              ClassSubject.subject_id == subject_id))
    if cs is None:
        raise NotFoundError("That subject is not part of your class curriculum.")
    existing = db.scalar(select(StudentSubject).where(StudentSubject.student_id == student.id,
                                                      StudentSubject.subject_id == subject_id))
    if existing is None:
        if active:
            db.add(StudentSubject(student_id=student.id, subject_id=subject_id, class_subject_id=cs.id))
    else:
        if not active:
            remaining = db.scalar(select(func.count(StudentSubject.id)).where(
                StudentSubject.student_id == student.id, StudentSubject.is_active.is_(True)))
            if remaining <= 1:
                raise DomainValidationError("You need at least one subject.")
        existing.is_active = active
    db.commit()


# --- assessments ----------------------------------------------------------------------------
def list_assessments(db: Session, student: StudentProfile, subject_id: int) -> list[AcademicRecord]:
    e = enrolment(db, student, subject_id)
    return list(db.scalars(select(AcademicRecord).where(AcademicRecord.student_subject_id == e.id)
                           .order_by(AcademicRecord.assessed_on, AcademicRecord.id)))


def _check_component(subject: Subject, component: AssessmentComponent) -> None:
    if component == AssessmentComponent.LAB and not subject.has_lab:
        raise DomainValidationError(f"{subject.name} has no practical/lab component.",
                                    details=[{"field": "component", "message": "No lab for this subject"}])


def add_assessment(db: Session, student: StudentProfile, subject_id: int, data: dict[str, Any]) -> AcademicRecord:
    ensure_editable(student)
    e = enrolment(db, student, subject_id)
    _check_component(e.subject, data["component"])
    _not_future(data["assessed_on"], "assessed_on")
    record = AcademicRecord(student_subject_id=e.id, **data)
    db.add(record)
    db.commit()
    return record


def _owned_assessment(db: Session, student: StudentProfile, record_id: int) -> AcademicRecord:
    record = db.scalar(select(AcademicRecord).join(StudentSubject)
                       .where(AcademicRecord.id == record_id, StudentSubject.student_id == student.id))
    if record is None:
        raise NotFoundError("Assessment not found.")
    return record


def update_assessment(db: Session, student: StudentProfile, record_id: int, data: dict[str, Any]) -> AcademicRecord:
    ensure_editable(student)
    record = _owned_assessment(db, student, record_id)
    merged = {"marks_obtained": record.marks_obtained, "max_marks": record.max_marks, **data}
    if merged["marks_obtained"] > merged["max_marks"]:
        raise DomainValidationError("Marks obtained cannot exceed the maximum.",
                                    details=[{"field": "marks_obtained", "message": "Exceeds maximum"}])
    if "component" in data:
        subject = db.get(StudentSubject, record.student_subject_id).subject
        _check_component(subject, data["component"])
    if "assessed_on" in data:
        _not_future(data["assessed_on"], "assessed_on")
    for key, value in data.items():
        setattr(record, key, value)
    db.commit()
    return record


def delete_assessment(db: Session, student: StudentProfile, record_id: int) -> None:
    ensure_editable(student)
    db.delete(_owned_assessment(db, student, record_id))
    db.commit()


# --- attendance & assignments (cumulative snapshots; one per day) -------------------------------
def record_attendance(db: Session, student: StudentProfile, subject_id: int, attended: int, held: int,
                      recorded_on: date | None) -> AttendanceRecord:
    ensure_editable(student)
    e = enrolment(db, student, subject_id)
    recorded_on = recorded_on or local_today()
    _not_future(recorded_on, "recorded_on")
    record = db.scalar(select(AttendanceRecord).where(AttendanceRecord.student_subject_id == e.id,
                                                      AttendanceRecord.recorded_on == recorded_on))
    if record is None:
        record = AttendanceRecord(student_subject_id=e.id, recorded_on=recorded_on, lectures_attended=attended,
                                  lectures_held=held)
        db.add(record)
    else:
        record.lectures_attended, record.lectures_held = attended, held
    db.commit()
    return record


def attendance_history(db: Session, student: StudentProfile, subject_id: int) -> list[AttendanceRecord]:
    e = enrolment(db, student, subject_id)
    return list(db.scalars(select(AttendanceRecord).where(AttendanceRecord.student_subject_id == e.id)
                           .order_by(AttendanceRecord.recorded_on)))


def record_assignments(db: Session, student: StudentProfile, subject_id: int, completed: int, total: int,
                       recorded_on: date | None) -> AssignmentRecord:
    ensure_editable(student)
    e = enrolment(db, student, subject_id)
    recorded_on = recorded_on or local_today()
    _not_future(recorded_on, "recorded_on")
    record = db.scalar(select(AssignmentRecord).where(AssignmentRecord.student_subject_id == e.id,
                                                      AssignmentRecord.recorded_on == recorded_on))
    if record is None:
        record = AssignmentRecord(student_subject_id=e.id, recorded_on=recorded_on, completed_assignments=completed,
                                  total_assignments=total)
        db.add(record)
    else:
        record.completed_assignments, record.total_assignments = completed, total
    db.commit()
    return record


def assignment_history(db: Session, student: StudentProfile, subject_id: int) -> list[AssignmentRecord]:
    e = enrolment(db, student, subject_id)
    return list(db.scalars(select(AssignmentRecord).where(AssignmentRecord.student_subject_id == e.id)
                           .order_by(AssignmentRecord.recorded_on)))


def delete_snapshot(db: Session, student: StudentProfile, model, record_id: int) -> None:
    ensure_editable(student)
    record = db.scalar(select(model).join(StudentSubject).where(model.id == record_id,
                                                                StudentSubject.student_id == student.id))
    if record is None:
        raise NotFoundError("Record not found.")
    db.delete(record)
    db.commit()


# --- study logs -----------------------------------------------------------------------------
def log_study(db: Session, student: StudentProfile, subject_id: int, minutes: int, studied_on: date | None,
              topic_id: int | None, note: str) -> StudyRecord:
    e = enrolment(db, student, subject_id)
    studied_on = studied_on or local_today()
    _not_future(studied_on, "studied_on")
    if topic_id is not None and not db.scalar(select(Topic.id).where(Topic.id == topic_id, Topic.subject_id == subject_id)):
        raise DomainValidationError("That topic does not belong to this subject.")
    logged_today = db.scalar(select(func.coalesce(func.sum(StudyRecord.minutes), 0)).where(
        StudyRecord.student_subject_id == e.id, StudyRecord.studied_on == studied_on)) or 0
    if logged_today + minutes > DAILY_STUDY_LIMIT_MINUTES:
        raise DomainValidationError("That would exceed 16 hours of study for this subject on one day.")
    record = StudyRecord(student_subject_id=e.id, studied_on=studied_on, minutes=minutes, source=StudySource.MANUAL,
                         topic_id=topic_id, note=note)
    db.add(record)
    db.commit()
    return record


def study_logs(db: Session, student: StudentProfile, subject_id: int, limit: int = 50) -> list[StudyRecord]:
    e = enrolment(db, student, subject_id)
    return list(db.scalars(select(StudyRecord).where(StudyRecord.student_subject_id == e.id)
                           .order_by(StudyRecord.studied_on.desc(), StudyRecord.id.desc()).limit(limit)))


def delete_study_log(db: Session, student: StudentProfile, record_id: int) -> None:
    record = db.scalar(select(StudyRecord).join(StudentSubject).where(StudyRecord.id == record_id,
                                                                      StudentSubject.student_id == student.id))
    if record is None:
        raise NotFoundError("Study log not found.")
    if record.source == StudySource.PLAN_TASK:
        raise DomainValidationError("This session came from your study plan — un-complete the task instead.")
    db.delete(record)
    db.commit()


# --- other subject inputs -------------------------------------------------------------------
def update_subject_details(db: Session, student: StudentProfile, subject_id: int, data: dict[str, Any]) -> StudentSubject:
    if "prerequisite_pct" in data:
        ensure_editable(student)  # earlier-semester results come from the college; study hours stay the student's
    e = enrolment(db, student, subject_id)
    for key, value in data.items():
        setattr(e, key, value)
    db.commit()
    return e


def rate_topic(db: Session, student: StudentProfile, topic_id: int, confidence: int) -> TopicRating:
    topic = db.get(Topic, topic_id)
    if topic is None:
        raise NotFoundError("Topic not found.")
    enrolment(db, student, topic.subject_id)
    rating = db.scalar(select(TopicRating).where(TopicRating.student_id == student.id, TopicRating.topic_id == topic_id))
    if rating is None:
        rating = TopicRating(student_id=student.id, topic_id=topic_id, confidence=confidence, source="self")
        db.add(rating)
    else:
        rating.confidence, rating.source = confidence, "self"  # the student's own view overrides derived ratings
    db.commit()
    return rating


def upsert_previous_performance(db: Session, student: StudentProfile, data: dict[str, Any]) -> PreviousPerformance:
    ensure_editable(student)
    if student.semester and data["semester"] >= student.semester:
        raise DomainValidationError("Previous performance must be for an earlier semester.",
                                    details=[{"field": "semester", "message": "Must be an earlier semester"}])
    record = db.scalar(select(PreviousPerformance).where(PreviousPerformance.student_id == student.id,
                                                         PreviousPerformance.semester == data["semester"]))
    if record is None:
        record = PreviousPerformance(student_id=student.id, **data)
        db.add(record)
    else:
        for key, value in data.items():
            setattr(record, key, value)
    db.commit()
    return record


def delete_previous_performance(db: Session, student: StudentProfile, record_id: int) -> None:
    ensure_editable(student)
    record = db.get(PreviousPerformance, record_id)
    if record is None or record.student_id != student.id:
        raise NotFoundError("Record not found.")
    db.delete(record)
    db.commit()


def record_exam_result(db: Session, student: StudentProfile, subject_id: int, score: float, notes: str) -> ExamResult:
    e = enrolment(db, student, subject_id, active_only=False)
    exam_date = e.class_subject.exam_date if e.class_subject else None
    if exam_date is not None and exam_date > local_today():
        raise DomainValidationError("You can record the actual result after the exam date.")
    result = db.scalar(select(ExamResult).where(ExamResult.student_subject_id == e.id))
    if result is None:
        result = ExamResult(student_subject_id=e.id, score=score, notes=notes)
        db.add(result)
    else:
        result.score, result.notes = score, notes
    db.commit()
    return result
