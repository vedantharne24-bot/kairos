"""Student academic data. Each write reports whether it triggered an automatic recalculation."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.auth.dependencies import DbSession, OnboardedStudent
from app.models import AssignmentRecord, AttendanceRecord
from app.schemas.academic import (
    AssessmentIn,
    AssessmentOut,
    AssessmentUpdate,
    AssignmentIn,
    AssignmentOut,
    AttendanceIn,
    AttendanceOut,
    AvailableSubjectOut,
    EnrolmentIn,
    StudyLogIn,
    StudyLogOut,
    SubjectDataOut,
    SubjectDetailsIn,
    TopicRatingIn,
)
from app.schemas.common import Mutation, RecalcOut
from app.services import academic_service as svc
from app.services.prediction_service import maybe_recalculate

router = APIRouter(prefix="/academic-data", tags=["academic-data"])


def _recalc(db, student) -> RecalcOut:
    return RecalcOut(**maybe_recalculate(db, student).__dict__)


@router.get("/subjects", response_model=list[SubjectDataOut])
def subjects(student: OnboardedStudent, db: DbSession):
    """All enrolled subjects with their current data, completeness and topics."""
    return svc.subjects_overview(db, student)


@router.get("/available-subjects", response_model=list[AvailableSubjectOut])
def available_subjects(student: OnboardedStudent, db: DbSession):
    return svc.available_subjects(db, student)


@router.put("/subjects/{subject_id}/enrolment", response_model=RecalcOut)
def set_enrolment(subject_id: int, data: EnrolmentIn, student: OnboardedStudent, db: DbSession):
    svc.set_enrolment(db, student, subject_id, data.active)
    return _recalc(db, student)


@router.patch("/subjects/{subject_id}", response_model=RecalcOut)
def update_details(subject_id: int, data: SubjectDetailsIn, student: OnboardedStudent, db: DbSession):
    """Self-reported weekly study hours and prerequisite subject marks."""
    svc.update_subject_details(db, student, subject_id, data.model_dump(exclude_unset=True))
    return _recalc(db, student)


# --- internal assessments -------------------------------------------------------------------
@router.get("/subjects/{subject_id}/assessments", response_model=list[AssessmentOut])
def list_assessments(subject_id: int, student: OnboardedStudent, db: DbSession):
    return svc.list_assessments(db, student, subject_id)


@router.post("/subjects/{subject_id}/assessments", response_model=Mutation[AssessmentOut],
             status_code=status.HTTP_201_CREATED)
def add_assessment(subject_id: int, data: AssessmentIn, student: OnboardedStudent, db: DbSession):
    record = svc.add_assessment(db, student, subject_id, data.model_dump())
    return Mutation(item=AssessmentOut.model_validate(record), recalculation=_recalc(db, student))


@router.patch("/assessments/{record_id}", response_model=Mutation[AssessmentOut])
def update_assessment(record_id: int, data: AssessmentUpdate, student: OnboardedStudent, db: DbSession):
    record = svc.update_assessment(db, student, record_id, data.model_dump(exclude_unset=True))
    return Mutation(item=AssessmentOut.model_validate(record), recalculation=_recalc(db, student))


@router.delete("/assessments/{record_id}", response_model=RecalcOut)
def delete_assessment(record_id: int, student: OnboardedStudent, db: DbSession):
    svc.delete_assessment(db, student, record_id)
    return _recalc(db, student)


# --- attendance -----------------------------------------------------------------------------
@router.get("/subjects/{subject_id}/attendance", response_model=list[AttendanceOut])
def attendance_history(subject_id: int, student: OnboardedStudent, db: DbSession):
    return svc.attendance_history(db, student, subject_id)


@router.post("/subjects/{subject_id}/attendance", response_model=Mutation[AttendanceOut])
def record_attendance(subject_id: int, data: AttendanceIn, student: OnboardedStudent, db: DbSession):
    """Save cumulative attendance (attended / held so far). One snapshot per day; re-saving updates it."""
    record = svc.record_attendance(db, student, subject_id, data.lectures_attended, data.lectures_held, data.recorded_on)
    return Mutation(item=AttendanceOut.model_validate(record), recalculation=_recalc(db, student))


@router.delete("/attendance/{record_id}", response_model=RecalcOut)
def delete_attendance(record_id: int, student: OnboardedStudent, db: DbSession):
    svc.delete_snapshot(db, student, AttendanceRecord, record_id)
    return _recalc(db, student)


# --- assignments ----------------------------------------------------------------------------
@router.get("/subjects/{subject_id}/assignments", response_model=list[AssignmentOut])
def assignment_history(subject_id: int, student: OnboardedStudent, db: DbSession):
    return svc.assignment_history(db, student, subject_id)


@router.post("/subjects/{subject_id}/assignments", response_model=Mutation[AssignmentOut])
def record_assignments(subject_id: int, data: AssignmentIn, student: OnboardedStudent, db: DbSession):
    record = svc.record_assignments(db, student, subject_id, data.completed_assignments, data.total_assignments,
                                    data.recorded_on)
    return Mutation(item=AssignmentOut.model_validate(record), recalculation=_recalc(db, student))


@router.delete("/assignments/{record_id}", response_model=RecalcOut)
def delete_assignments(record_id: int, student: OnboardedStudent, db: DbSession):
    svc.delete_snapshot(db, student, AssignmentRecord, record_id)
    return _recalc(db, student)


# --- study logs -----------------------------------------------------------------------------
@router.get("/subjects/{subject_id}/study-logs", response_model=list[StudyLogOut])
def study_logs(subject_id: int, student: OnboardedStudent, db: DbSession):
    return svc.study_logs(db, student, subject_id)


@router.post("/subjects/{subject_id}/study-logs", response_model=Mutation[StudyLogOut],
             status_code=status.HTTP_201_CREATED)
def log_study(subject_id: int, data: StudyLogIn, student: OnboardedStudent, db: DbSession):
    record = svc.log_study(db, student, subject_id, data.minutes, data.studied_on, data.topic_id, data.note)
    return Mutation(item=StudyLogOut.model_validate(record), recalculation=_recalc(db, student))


@router.delete("/study-logs/{record_id}", response_model=RecalcOut)
def delete_study_log(record_id: int, student: OnboardedStudent, db: DbSession):
    svc.delete_study_log(db, student, record_id)
    return _recalc(db, student)


# --- topics ---------------------------------------------------------------------------------
@router.put("/topics/{topic_id}/rating", response_model=dict)
def rate_topic(topic_id: int, data: TopicRatingIn, student: OnboardedStudent, db: DbSession):
    """Self-assessed topic confidence (1-5). Feeds weak-subject reasons, recommendations and the plan."""
    rating = svc.rate_topic(db, student, topic_id, data.confidence)
    return {"topic_id": rating.topic_id, "confidence": rating.confidence}
