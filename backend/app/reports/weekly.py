"""Weekly performance reports: a dated snapshot of predictions, data and progress for one week."""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import DomainValidationError, NotFoundError
from app.core.time import local_today, utcnow, week_start
from app.models import (
    Achievement,
    Alert,
    Prediction,
    Recommendation,
    StudentProfile,
    StudentSubject,
    StudyPlan,
    StudyPlanTask,
    StudyRecord,
    WeeklyReport,
)
from app.models.enums import RecommendationStatus, RiskLevel, TaskStatus
from app.services.settings_service import get_thresholds


def _latest_before(db: Session, student_id: int, moment: datetime) -> Prediction | None:
    return db.scalars(
        select(Prediction).where(Prediction.student_id == student_id, Prediction.is_superseded.is_(False),
                                 Prediction.created_at < moment)
        .options(selectinload(Prediction.subjects)).order_by(Prediction.created_at.desc()).limit(1)
    ).first()


def _mean(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return round(sum(present) / len(present), 1) if present else None


def build_content(db: Session, student: StudentProfile, start: date, now: datetime | None = None) -> tuple[dict, int]:
    end = start + timedelta(days=6)
    week_end_moment = datetime.combine(end + timedelta(days=1), time.min)
    current = _latest_before(db, student.id, min(week_end_moment, now or utcnow()) + timedelta(seconds=1))
    if current is None:
        raise DomainValidationError("Generate your first prediction before creating a report.")
    previous = _latest_before(db, student.id, datetime.combine(start, time.min))
    prev_subjects = {sp.subject_id: sp for sp in previous.subjects} if previous else {}

    subjects = []
    for sp in sorted(current.subjects, key=lambda s: s.priority_rank):
        f = sp.features
        before = prev_subjects.get(sp.subject_id)
        subjects.append({
            "subject_id": sp.subject_id, "code": sp.subject.code, "name": sp.subject.name,
            "predicted_score": sp.predicted_score, "change": round(sp.predicted_score - before.predicted_score, 1) if before else None,
            "risk_level": sp.risk_level.value, "previous_risk_level": before.risk_level.value if before else None,
            "pass_probability": sp.pass_probability, "attendance_pct": f.get("attendance_pct"),
            "internal_pct": f.get("internal_pct"), "assignment_completion_pct": f.get("assignment_completion_pct"),
            "study_hours_per_week": f.get("study_hours_per_week"),
        })

    enrolments = {e.id: e.subject.name for e in db.scalars(select(StudentSubject).where(StudentSubject.student_id == student.id))}
    logged = Counter()
    for ss_id, minutes in db.execute(
        select(StudyRecord.student_subject_id, func.sum(StudyRecord.minutes))
        .where(StudyRecord.student_subject_id.in_(list(enrolments) or [0]), StudyRecord.studied_on >= start,
               StudyRecord.studied_on <= end)
        .group_by(StudyRecord.student_subject_id)
    ):
        logged[enrolments[ss_id]] += int(minutes or 0)

    tasks = list(db.scalars(select(StudyPlanTask).join(StudyPlan).where(
        StudyPlan.student_id == student.id, StudyPlanTask.scheduled_date >= start, StudyPlanTask.scheduled_date <= end)))
    planned = sum(t.duration_minutes for t in tasks)
    completed = sum(t.duration_minutes for t in tasks if t.status == TaskStatus.COMPLETED)

    alerts = list(db.scalars(select(Alert).where(
        Alert.student_id == student.id, Alert.created_at >= datetime.combine(start, time.min),
        Alert.created_at < week_end_moment).order_by(Alert.created_at.desc())))
    achievements = list(db.scalars(select(Achievement).where(
        Achievement.student_id == student.id, Achievement.awarded_at >= datetime.combine(start, time.min),
        Achievement.awarded_at < week_end_moment)))
    recommendations = list(db.scalars(select(Recommendation).where(
        Recommendation.student_id == student.id, Recommendation.status == RecommendationStatus.ACTIVE)
        .order_by(Recommendation.priority, Recommendation.id).limit(5)))

    target = student.target_score
    weak = [s["name"] for s in subjects if s["risk_level"] != RiskLevel.LOW.value or s["predicted_score"] < target - 5]
    strong = [s["name"] for s in sorted(subjects, key=lambda s: -s["predicted_score"])
              if s["risk_level"] == RiskLevel.LOW.value and s["predicted_score"] >= target]

    highlights: list[str] = []
    if previous is not None:
        delta = current.overall_score - previous.overall_score
        if abs(delta) >= 0.5:
            highlights.append(f"Overall prediction {'rose' if delta > 0 else 'fell'} {abs(delta):.1f} marks to "
                              f"{current.overall_score:.0f}/100.")
        else:
            highlights.append(f"Overall prediction held steady at {current.overall_score:.0f}/100.")
    else:
        highlights.append(f"Your first weekly snapshot: {current.overall_score:.0f}/100 predicted overall.")
    for s in subjects:
        if s["previous_risk_level"] and s["previous_risk_level"] != s["risk_level"]:
            better = RiskLevel(s["risk_level"]).rank < RiskLevel(s["previous_risk_level"]).rank
            highlights.append(f"{s['name']} moved from {s['previous_risk_level']} to {s['risk_level']} risk"
                              f"{' — well done' if better else ''}.")
    if planned:
        highlights.append(f"You completed {completed / planned:.0%} of your planned study time "
                          f"({completed // 60} h {completed % 60} min of {planned // 60} h {planned % 60} min).")
    if alerts:
        highlights.append(f"{len(alerts)} early warning{'s' if len(alerts) != 1 else ''} this week.")
    for a in achievements:
        highlights.append(f"Badge earned: {a.title}.")

    th = get_thresholds(db)
    content = {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "prediction": {
            "id": current.id, "overall_score": current.overall_score, "interval_low": current.interval_low,
            "interval_high": current.interval_high, "pass_probability": current.pass_probability,
            "risk_level": current.risk_level.value, "created_at": current.created_at.isoformat(),
            "previous_score": previous.overall_score if previous else None,
            "previous_risk_level": previous.risk_level.value if previous else None,
            "change": round(current.overall_score - previous.overall_score, 1) if previous else None,
        },
        "subjects": subjects,
        "weak_subjects": weak,
        "strong_subjects": strong,
        "attendance_avg": _mean([s["attendance_pct"] for s in subjects]),
        "attendance_threshold": th.attendance_warning_pct,
        "assignment_completion_avg": _mean([s["assignment_completion_pct"] for s in subjects]),
        "study": {
            "logged_minutes": sum(logged.values()),
            "logged_by_subject": [{"subject": k, "minutes": v} for k, v in logged.most_common()],
            "planned_minutes": planned,
            "completed_minutes": completed,
            "plan_completion_pct": round(completed / planned * 100, 1) if planned else None,
            "hours_per_week_avg": _mean([s["study_hours_per_week"] for s in subjects]),
        },
        "recommendations": [{"title": r.title, "subject": r.subject.name if r.subject else None,
                             "estimated_impact": r.estimated_impact, "priority": r.priority} for r in recommendations],
        "alerts": {
            "total": len(alerts),
            "by_severity": dict(Counter(a.severity.value for a in alerts)),
            "items": [{"title": a.title, "severity": a.severity.value, "created_at": a.created_at.isoformat()}
                      for a in alerts[:5]],
        },
        "achievements": [{"title": a.title, "description": a.description} for a in achievements],
        "highlights": highlights,
        "disclaimer": "Predictions are AI-generated estimates based on your academic data; they are not guaranteed results.",
    }
    return content, current.id


def generate(db: Session, student: StudentProfile, start: date | None = None, now: datetime | None = None) -> WeeklyReport:
    start = week_start(start or local_today())
    content, prediction_id = build_content(db, student, start, now)
    report = db.scalar(select(WeeklyReport).where(WeeklyReport.student_id == student.id, WeeklyReport.week_start == start))
    if report is None:
        report = WeeklyReport(student_id=student.id, week_start=start, week_end=start + timedelta(days=6), content=content,
                              prediction_id=prediction_id, generated_at=now or utcnow())
        db.add(report)
    else:
        report.content, report.prediction_id, report.generated_at = content, prediction_id, now or utcnow()
    db.commit()
    return report


def ensure_current(db: Session, student: StudentProfile) -> WeeklyReport | None:
    """Automatic report generation (runs at most once a day per student, on dashboard visits)."""
    today = local_today()
    if student.last_daily_check_on == today or student.onboarding_completed_at is None:
        return None
    student.last_daily_check_on = today
    th = get_thresholds(db)
    latest = db.scalars(select(WeeklyReport).where(WeeklyReport.student_id == student.id)
                        .order_by(WeeklyReport.generated_at.desc()).limit(1)).first()
    due = latest is None or (utcnow() - latest.generated_at).days >= th.report_frequency_days \
        or latest.week_start != week_start(today)
    has_prediction = db.scalar(select(Prediction.id).where(Prediction.student_id == student.id).limit(1))
    if due and has_prediction:
        return generate(db, student)
    db.commit()
    return None


def list_reports(db: Session, student_id: int) -> list[WeeklyReport]:
    return list(db.scalars(select(WeeklyReport).where(WeeklyReport.student_id == student_id)
                           .order_by(WeeklyReport.week_start.desc())))


def get_report(db: Session, student_id: int, report_id: int) -> WeeklyReport:
    report = db.get(WeeklyReport, report_id)
    if report is None or report.student_id != student_id:
        raise NotFoundError("Report not found.")
    return report
