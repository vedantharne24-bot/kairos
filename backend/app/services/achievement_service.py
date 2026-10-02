"""Achievement badges awarded from real data (Loyalty stage of the journey)."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.ml.feature_builder import SubjectContext
from app.models import Achievement, Prediction, StudentProfile, StudyPlan, StudyPlanTask, User
from app.models.enums import RiskLevel, TaskStatus

CATALOG: dict[str, tuple[str, str]] = {
    "first_forecast": ("First Forecast", "Generated your first AI performance prediction."),
    "full_picture": ("Full Picture", "Added complete academic data for every subject."),
    "on_the_rise": ("On the Rise", "Raised your overall predicted score by 5+ marks since your first prediction."),
    "out_of_the_red": ("Out of the Red", "Moved a subject out of high risk."),
    "momentum": ("Momentum", "Completed study-plan tasks on 3 consecutive days."),
    "plan_keeper": ("Plan Keeper", "Completed at least 80% of a weekly study plan."),
    "front_row": ("Front Row", "85%+ attendance in every subject."),
    "clean_slate": ("Clean Slate", "Every assignment completed."),
    "study_circle": ("Study Circle", "A classmate joined Kairos with your invite link."),
}


def award(db: Session, student_id: int, code: str, when=None) -> Achievement | None:
    exists = db.scalar(select(Achievement.id).where(Achievement.student_id == student_id, Achievement.code == code))
    if exists:
        return None
    title, description = CATALOG[code]
    achievement = Achievement(student_id=student_id, code=code, title=title, description=description,
                              awarded_at=when or utcnow())
    db.add(achievement)
    return achievement


def after_prediction(
    db: Session, student: StudentProfile, current: Prediction, previous: Prediction | None,
    contexts: list[SubjectContext], when=None,
) -> None:
    award(db, student.id, "first_forecast", when)
    if contexts and all(c.completeness == 1.0 for c in contexts):
        award(db, student.id, "full_picture", when)
    first = db.scalar(select(Prediction).where(Prediction.student_id == student.id, Prediction.is_superseded.is_(False))
                      .order_by(Prediction.created_at).limit(1))
    if first is not None and current.overall_score - first.overall_score >= 5:
        award(db, student.id, "on_the_rise", when)
    if previous is not None:
        was_high = {sp.subject_id for sp in previous.subjects if sp.risk_level == RiskLevel.HIGH}
        if any(sp.subject_id in was_high and sp.risk_level != RiskLevel.HIGH for sp in current.subjects):
            award(db, student.id, "out_of_the_red", when)
    attendance = [c.features.get("attendance_pct") for c in contexts]
    if attendance and all(a is not None and a >= 85 for a in attendance):
        award(db, student.id, "front_row", when)
    if contexts and all(c.assignments and c.assignments[1] > 0 and c.pending_assignments == 0 for c in contexts):
        award(db, student.id, "clean_slate", when)


def after_task_update(db: Session, student: StudentProfile, plan: StudyPlan, today: date) -> None:
    days = set(db.scalars(
        select(func.date(StudyPlanTask.completed_at)).join(StudyPlan)
        .where(StudyPlan.student_id == student.id, StudyPlanTask.status == TaskStatus.COMPLETED,
               StudyPlanTask.completed_at >= utcnow() - timedelta(days=3))
    ))
    completed_days = {d if isinstance(d, date) else date.fromisoformat(str(d)) for d in days if d}
    if all((today - timedelta(days=i)) in completed_days for i in range(3)):
        award(db, student.id, "momentum")
    total = sum(t.duration_minutes for t in plan.tasks)
    done = sum(t.duration_minutes for t in plan.tasks if t.status == TaskStatus.COMPLETED)
    if total and done / total >= 0.8:
        award(db, student.id, "plan_keeper")


def after_referral(db: Session, referrer: User) -> None:
    if referrer.student_profile is not None:
        award(db, referrer.student_profile.id, "study_circle")
