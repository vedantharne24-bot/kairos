"""Student profile, onboarding and dashboard aggregation."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.errors import ConflictError, DomainValidationError, NotFoundError
from app.core.time import local_today, utcnow
from app.ml.feature_builder import build_contexts
from app.models import (
    Achievement,
    Alert,
    ClassSection,
    ClassSubject,
    ExamResult,
    PreviousPerformance,
    Recommendation,
    StudentProfile,
    StudentSubject,
    StudyPlan,
    StudyRecord,
    User,
    WeeklyReport,
)
from app.models.enums import PredictionTrigger, RecommendationStatus
from app.reports import weekly
from app.services import alert_service, plan_service, prediction_service
from app.services.achievement_service import CATALOG
from app.services.settings_service import get_thresholds

ONBOARDING_STEPS = ["profile", "subjects", "academic_data", "preferences", "review"]


def class_view(cls: ClassSection | None) -> dict[str, Any] | None:
    if cls is None:
        return None
    return {"id": cls.id, "code": cls.code, "name": cls.name, "program": cls.program, "semester": cls.semester,
            "year_of_study": cls.year_of_study, "academic_year": cls.academic_year,
            "institution": cls.institution.name if cls.institution else None}


def profile_view(db: Session, student: StudentProfile) -> dict[str, Any]:
    user: User = student.user
    previous = list(db.scalars(select(PreviousPerformance).where(PreviousPerformance.student_id == student.id)
                               .order_by(PreviousPerformance.semester)))
    referrals = db.scalar(select(func.count(User.id)).where(User.referred_by_id == user.id)) or 0
    return {
        "full_name": user.full_name, "email": user.email, "class_section": class_view(student.class_section),
        "roll_number": student.roll_number, "program": student.program, "year_of_study": student.year_of_study,
        "semester": student.semester, "target_score": student.target_score,
        "weekly_study_hours_available": student.weekly_study_hours_available, "study_days": student.study_day_list,
        "session_minutes": student.session_minutes, "share_with_faculty": student.share_with_faculty,
        "notify_email": student.notify_email, "notify_whatsapp": student.notify_whatsapp, "phone": student.phone,
        "onboarding_step": student.onboarding_step, "onboarding_completed_at": student.onboarding_completed_at,
        "previous_performance": [{"id": p.id, "semester": p.semester, "sgpa": p.sgpa, "percentage": p.percentage,
                                  "backlogs": p.backlogs, "source": p.source} for p in previous],
        "referral_code": user.referral_code, "referrals": referrals,
        "college": {"enabled": get_settings().college_enabled, "linked": student.prn is not None, "prn": student.prn,
                    "linked_at": student.college_linked_at, "synced_at": student.college_synced_at},
    }


def update_profile(db: Session, student: StudentProfile, changes: dict[str, Any]) -> None:
    if "full_name" in changes and changes["full_name"]:
        student.user.full_name = changes.pop("full_name").strip()
    if "study_days" in changes and changes["study_days"] is not None:
        student.study_days = ",".join(changes.pop("study_days"))
    if changes.get("notify_whatsapp") and not (changes.get("phone") or student.phone):
        raise DomainValidationError("Add a phone number to receive WhatsApp alerts.",
                                    details=[{"field": "phone", "message": "Required for WhatsApp alerts"}])
    for key, value in changes.items():
        setattr(student, key, value)
    db.commit()


def join_class(db: Session, student: StudentProfile, class_section_id: int, roll_number: str) -> None:
    if student.prn is not None:
        raise ConflictError("Your class comes from your college record.", details={"managed_by": "college"})
    cls = db.get(ClassSection, class_section_id)
    if cls is None:
        raise NotFoundError("Class not found.")
    roll_number = roll_number.strip().upper()
    taken = db.scalar(select(StudentProfile.id).where(StudentProfile.class_section_id == cls.id,
                                                      StudentProfile.roll_number == roll_number,
                                                      StudentProfile.id != student.id))
    if taken:
        raise ConflictError("That roll number is already registered in this class.",
                            details=[{"field": "roll_number", "message": "Already registered"}])
    student.class_section_id, student.roll_number = cls.id, roll_number
    student.program, student.year_of_study, student.semester = cls.program, cls.year_of_study, cls.semester
    existing = {ss.subject_id: ss for ss in student.subjects}
    for cs in db.scalars(select(ClassSubject).where(ClassSubject.class_section_id == cls.id)):
        if cs.subject_id in existing:
            existing[cs.subject_id].class_subject_id = cs.id
        elif not cs.is_elective:
            db.add(StudentSubject(student_id=student.id, subject_id=cs.subject_id, class_subject_id=cs.id))
    student.onboarding_step = max(student.onboarding_step, 1)
    db.commit()
    db.refresh(student)


def complete_onboarding(db: Session, student: StudentProfile) -> dict[str, Any]:
    if student.class_section_id is None:
        raise DomainValidationError("Choose your class first.")
    contexts = build_contexts(db, student, local_today())
    if not contexts:
        raise DomainValidationError("Add at least one subject.")
    if all(c.completeness == 0 for c in contexts):
        raise DomainValidationError("Add academic data for at least one subject to generate a prediction.")
    prediction = prediction_service.run_prediction(db, student, PredictionTrigger.ONBOARDING, contexts=contexts)
    plan_service.generate_plan(db, student, prediction)
    student.onboarding_completed_at = student.onboarding_completed_at or utcnow()
    student.onboarding_step = len(ONBOARDING_STEPS)
    db.commit()
    weekly.generate(db, student)
    return {"prediction_id": prediction.id}


def run_daily_checks(db: Session, student: StudentProfile) -> None:
    """Once per day: activity-based early warnings and the automatic weekly report."""
    today = local_today()
    if student.onboarding_completed_at is None or student.last_daily_check_on == today:
        return
    latest = prediction_service.latest_prediction(db, student.id)
    if latest is not None:
        contexts = build_contexts(db, student, today)
        risks = {sp.subject_id: sp.risk_level for sp in latest.subjects}
        th = get_thresholds(db)
        alert_service.persist(db, student, alert_service.data_candidates(contexts, risks, th), th)
        db.flush()
    weekly.ensure_current(db, student)  # sets last_daily_check_on and commits


def dashboard(db: Session, student: StudentProfile) -> dict[str, Any]:
    run_daily_checks(db, student)
    latest = prediction_service.latest_prediction(db, student.id)
    plan = plan_service.current_plan(db, student.id)
    today = local_today()
    exams = list(db.scalars(
        select(ClassSubject).join(StudentSubject, StudentSubject.class_subject_id == ClassSubject.id)
        .where(StudentSubject.student_id == student.id, StudentSubject.is_active.is_(True),
               ClassSubject.exam_date >= today).order_by(ClassSubject.exam_date)
    ))
    recommendations = list(db.scalars(
        select(Recommendation).where(Recommendation.student_id == student.id,
                                     Recommendation.status == RecommendationStatus.ACTIVE)
        .order_by(Recommendation.priority, Recommendation.id).limit(4)))
    alerts = list(db.scalars(select(Alert).where(Alert.student_id == student.id)
                             .order_by(Alert.created_at.desc()).limit(3)))
    unread = db.scalar(select(func.count(Alert.id)).where(Alert.student_id == student.id, Alert.is_read.is_(False)))
    report = db.scalars(select(WeeklyReport).where(WeeklyReport.student_id == student.id)
                        .order_by(WeeklyReport.week_start.desc()).limit(1)).first()
    badges = db.scalar(select(func.count(Achievement.id)).where(Achievement.student_id == student.id))
    today_tasks = [t for t in plan.tasks if t.scheduled_date == today] if plan else []
    return {
        "student": {"name": student.user.full_name, "first_name": student.user.full_name.split()[0],
                    "class_section": class_view(student.class_section), "target_score": student.target_score,
                    "weekly_hours_available": student.weekly_study_hours_available,
                    "onboarding_completed": student.onboarding_completed_at is not None},
        "prediction": prediction_service.prediction_detail(db, student, latest) if latest else None,
        "history": prediction_service.prediction_history(db, student.id, limit=16),
        "recommendations": recommendations,
        "plan": None if plan is None else {
            "id": plan.id, "week_start": plan.week_start, "week_end": plan.week_end,
            "progress": plan_service.plan_progress(plan), "today": today_tasks,
            "is_stale": latest is not None and plan.prediction_id != latest.id,
        },
        "alerts": {"unread": unread or 0, "latest": alerts},
        "report": None if report is None else {"id": report.id, "week_start": report.week_start,
                                               "week_end": report.week_end, "generated_at": report.generated_at,
                                               "highlights": report.content.get("highlights", [])[:3]},
        "upcoming_exams": [{"subject_id": cs.subject_id, "subject": cs.subject.name, "code": cs.subject.code,
                            "exam_date": cs.exam_date, "days_left": (cs.exam_date - today).days} for cs in exams],
        "badges": badges or 0,
        "today": today,
    }


def progress(db: Session, student: StudentProfile) -> dict[str, Any]:
    history = prediction_service.prediction_history(db, student.id, limit=60)
    achievements = list(db.scalars(select(Achievement).where(Achievement.student_id == student.id)
                                   .order_by(Achievement.awarded_at)))
    enrolments = {e.id: e for e in student.subjects}
    since = local_today() - timedelta(weeks=8)
    weekly_minutes: dict[str, int] = {}
    for studied_on, minutes in db.execute(
        select(StudyRecord.studied_on, StudyRecord.minutes)
        .where(StudyRecord.student_subject_id.in_(list(enrolments) or [0]), StudyRecord.studied_on >= since)
    ):
        key = (studied_on - timedelta(days=studied_on.weekday())).isoformat()
        weekly_minutes[key] = weekly_minutes.get(key, 0) + minutes
    plans = list(db.scalars(select(StudyPlan).where(StudyPlan.student_id == student.id)
                            .options(selectinload(StudyPlan.tasks)).order_by(StudyPlan.week_start.desc()).limit(8)))
    results = {r.student_subject_id: r for r in db.scalars(
        select(ExamResult).where(ExamResult.student_subject_id.in_(list(enrolments) or [0])))}
    latest = prediction_service.latest_prediction(db, student.id)
    latest_by_subject = {sp.subject_id: sp for sp in latest.subjects} if latest else {}
    outcomes = []
    for enrolment in enrolments.values():
        result = results.get(enrolment.id)
        sp = latest_by_subject.get(enrolment.subject_id)
        exam_date = enrolment.class_subject.exam_date if enrolment.class_subject else None
        outcomes.append({
            "subject_id": enrolment.subject_id, "subject": enrolment.subject.name, "exam_date": exam_date,
            "exam_passed": exam_date is not None and exam_date < local_today(),
            "predicted_score": sp.predicted_score if sp else None,
            "actual_score": result.score if result else None,
        })
    earned = {a.code for a in achievements}
    return {
        "history": history,
        "study_minutes_by_week": [{"week_start": k, "minutes": v} for k, v in sorted(weekly_minutes.items())],
        "plans": [{"id": p.id, "week_start": p.week_start, "week_end": p.week_end, "status": p.status.value,
                   **plan_service.plan_progress(p)} for p in plans],
        "achievements": [{"code": a.code, "title": a.title, "description": a.description, "awarded_at": a.awarded_at}
                         for a in achievements],
        "locked_achievements": [{"code": code, "title": title, "description": description}
                                for code, (title, description) in CATALOG.items() if code not in earned],
        "exam_outcomes": outcomes,
    }
