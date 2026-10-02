from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.auth.dependencies import CurrentStudent, DbSession, OnboardedStudent
from app.schemas.common import Message, Mutation, RecalcOut, jsonable
from app.schemas.engagement import AlertOut
from app.schemas.planning import TaskOut
from app.schemas.prediction import RecommendationOut
from app.schemas.student import (
    ExamResultIn,
    JoinClassIn,
    PreviousPerformanceIn,
    PreviousPerformanceOut,
    ProfileOut,
    ProfileUpdate,
    ReferralOut,
)
from app.services import academic_service, prediction_service, student_service

router = APIRouter(prefix="/students/me", tags=["students"])


@router.get("/profile", response_model=ProfileOut)
def get_profile(student: CurrentStudent, db: DbSession):
    return student_service.profile_view(db, student)


@router.patch("/profile", response_model=ProfileOut)
def update_profile(data: ProfileUpdate, student: CurrentStudent, db: DbSession):
    student_service.update_profile(db, student, data.model_dump(exclude_unset=True))
    return student_service.profile_view(db, student)


@router.post("/class", response_model=ProfileOut)
def join_class(data: JoinClassIn, student: CurrentStudent, db: DbSession):
    """Onboarding step 1: choose class + roll number; enrols the class's core subjects."""
    student_service.join_class(db, student, data.class_section_id, data.roll_number)
    return student_service.profile_view(db, student)


@router.post("/onboarding/complete")
def complete_onboarding(student: OnboardedStudent, db: DbSession) -> dict[str, Any]:
    """Final onboarding step: generates the first prediction, study plan and weekly report."""
    return student_service.complete_onboarding(db, student)


@router.get("/dashboard")
def dashboard(student: OnboardedStudent, db: DbSession) -> dict[str, Any]:
    data = student_service.dashboard(db, student)
    data["recommendations"] = [RecommendationOut.model_validate(r).model_dump(mode="json") for r in data["recommendations"]]
    data["alerts"]["latest"] = [AlertOut.model_validate(a).model_dump(mode="json") for a in data["alerts"]["latest"]]
    if data["plan"]:
        data["plan"]["today"] = [TaskOut.model_validate(t).model_dump(mode="json") for t in data["plan"]["today"]]
    return jsonable(data)


@router.get("/progress")
def progress(student: OnboardedStudent, db: DbSession) -> dict[str, Any]:
    return jsonable(student_service.progress(db, student))


@router.get("/previous-performance", response_model=list[PreviousPerformanceOut])
def previous_performance(student: CurrentStudent, db: DbSession):
    return student_service.profile_view(db, student)["previous_performance"]


@router.put("/previous-performance", response_model=Mutation[PreviousPerformanceOut])
def upsert_previous_performance(data: PreviousPerformanceIn, student: CurrentStudent, db: DbSession):
    record = academic_service.upsert_previous_performance(db, student, data.model_dump())
    recalc = prediction_service.maybe_recalculate(db, student)
    return Mutation(item=PreviousPerformanceOut(id=record.id, semester=record.semester, sgpa=record.sgpa,
                                                percentage=record.percentage, backlogs=record.backlogs),
                    recalculation=RecalcOut(**recalc.__dict__))


@router.delete("/previous-performance/{record_id}", response_model=Message)
def delete_previous_performance(record_id: int, student: CurrentStudent, db: DbSession):
    academic_service.delete_previous_performance(db, student, record_id)
    prediction_service.maybe_recalculate(db, student)
    return Message(message="Deleted.")


@router.put("/results/{subject_id}", response_model=Message)
def record_result(subject_id: int, data: ExamResultIn, student: OnboardedStudent, db: DbSession):
    """Record the actual end-semester result (used for accuracy tracking and future retraining)."""
    academic_service.record_exam_result(db, student, subject_id, data.score, data.notes)
    return Message(message="Result saved. Thank you — this helps improve future predictions.")


@router.get("/referral", response_model=ReferralOut)
def referral(student: CurrentStudent, db: DbSession):
    view = student_service.profile_view(db, student)
    return ReferralOut(referral_code=view["referral_code"], referrals=view["referrals"],
                       share_path=f"/register?ref={view['referral_code']}")

