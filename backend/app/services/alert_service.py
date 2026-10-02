"""Early-warning engine.

Candidates are produced from the latest prediction (compared with the previous one) and from the
student's current data. Anti-spam rules:
* the same ``dedupe_key`` is not re-issued within the cooldown unless its severity increased;
* at most ``max_alerts_per_run`` new alerts per evaluation, most severe first.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.thresholds import Thresholds
from app.core.time import utcnow
from app.ml.feature_builder import SubjectContext
from app.models import Alert, Prediction, StudentProfile
from app.models.enums import AlertSeverity, RiskLevel
from app.services.notification_service import queue_alert_notifications

MIN_STUDY_DROP_MINUTES = 60  # ignore small week-to-week noise in logged study time


@dataclass
class Candidate:
    alert_type: str
    severity: AlertSeverity
    title: str
    message: str
    dedupe_key: str
    subject_id: int | None = None
    details: dict[str, Any] = field(default_factory=dict)


def prediction_candidates(
    current: Prediction, previous: Prediction | None, contexts: list[SubjectContext], th: Thresholds,
    advice: dict[int, str],
) -> list[Candidate]:
    out: list[Candidate] = []
    by_subject_prev = {sp.subject_id: sp for sp in previous.subjects} if previous else {}

    if previous is not None:
        delta = current.overall_score - previous.overall_score
        if delta <= -th.overall_drop_warning:
            out.append(Candidate("overall_drop", AlertSeverity.WARNING, f"Overall prediction down {abs(delta):.1f} marks",
                                 f"Your overall predicted score moved from {previous.overall_score:.0f} to "
                                 f"{current.overall_score:.0f}. Check which subjects changed and your next best actions.",
                                 "overall_drop", details={"from": previous.overall_score, "to": current.overall_score}))
        elif delta >= 5:
            out.append(Candidate("prediction_improved", AlertSeverity.INFO, f"Up {delta:.1f} marks — nice work",
                                 f"Your overall predicted score rose from {previous.overall_score:.0f} to "
                                 f"{current.overall_score:.0f}. Keep the momentum going.", "prediction_improved"))
        if RiskLevel(current.risk_level).rank > RiskLevel(previous.risk_level).rank:
            severity = AlertSeverity.CRITICAL if current.risk_level == RiskLevel.HIGH else AlertSeverity.WARNING
            out.append(Candidate("risk_increase", severity, f"Overall risk rose to {current.risk_level.value.upper()}",
                                 f"Your overall risk level changed from {previous.risk_level.value} to "
                                 f"{current.risk_level.value}. Your recommendations have been updated.",
                                 f"risk_increase:{current.risk_level.value}"))

    for sp in current.subjects:
        name = sp.subject.name
        prev = by_subject_prev.get(sp.subject_id)
        tip = advice.get(sp.subject_id, "")
        if prev is not None:
            drop = prev.predicted_score - sp.predicted_score
            if drop >= th.prediction_drop_warning:
                severity = AlertSeverity.CRITICAL if drop >= th.prediction_drop_critical else AlertSeverity.WARNING
                out.append(Candidate("prediction_drop", severity, f"{name}: prediction down {drop:.1f} marks",
                                     f"Your predicted performance in {name} has decreased from {prev.predicted_score:.0f} "
                                     f"to {sp.predicted_score:.0f} compared with your previous prediction. {tip}".strip(),
                                     f"prediction_drop:{sp.subject_id}", sp.subject_id,
                                     {"from": prev.predicted_score, "to": sp.predicted_score}))
        if sp.risk_level == RiskLevel.HIGH and (prev is None or prev.risk_level != RiskLevel.HIGH):
            out.append(Candidate("subject_high_risk", AlertSeverity.CRITICAL, f"{name} is now high risk",
                                 f"{name} is predicted at {sp.predicted_score:.0f}/100 with a "
                                 f"{sp.pass_probability:.0%} chance of passing. {tip}".strip(),
                                 f"subject_high_risk:{sp.subject_id}", sp.subject_id))
    out += data_candidates(contexts, {sp.subject_id: sp.risk_level for sp in current.subjects}, th)
    return out


def data_candidates(
    contexts: list[SubjectContext], risk_by_subject: dict[int, RiskLevel], th: Thresholds
) -> list[Candidate]:
    out: list[Candidate] = []
    for ctx in contexts:
        sid, name, f = ctx.subject.id, ctx.subject.name, ctx.features
        attendance = f.get("attendance_pct")
        if attendance is not None and attendance < th.attendance_warning_pct:
            severity = AlertSeverity.CRITICAL if attendance < th.attendance_critical_pct else AlertSeverity.WARNING
            out.append(Candidate("low_attendance", severity, f"{name} attendance at {attendance:.0f}%",
                                 f"Your attendance in {name} is below {th.attendance_warning_pct:.0f}%. Attend upcoming "
                                 "lectures and check your institution's attendance rule for exam eligibility.",
                                 f"low_attendance:{sid}", sid, {"attendance_pct": attendance}))
        completion = f.get("assignment_completion_pct")
        if completion is not None and completion < th.assignment_warning_pct:
            out.append(Candidate("low_assignments", AlertSeverity.WARNING,
                                 f"{name}: {ctx.pending_assignments} assignments pending",
                                 f"Only {completion:.0f}% of {name} assignments are complete. Clearing them is a quick win.",
                                 f"low_assignments:{sid}", sid))
        if ctx.has_study_logs and ctx.study_minutes_prev_21d > 0:
            weekly_before = ctx.study_minutes_prev_21d / 3
            if ctx.study_minutes_last_7d < th.study_drop_ratio * weekly_before                     and weekly_before - ctx.study_minutes_last_7d >= MIN_STUDY_DROP_MINUTES:
                out.append(Candidate("study_drop", AlertSeverity.WARNING, f"Study activity dropped in {name}",
                                     f"You logged {ctx.study_minutes_last_7d / 60:.1f} h of {name} study in the last 7 days, "
                                     f"down from about {weekly_before / 60:.1f} h/week before.",
                                     f"study_drop:{sid}", sid))
        risk = risk_by_subject.get(sid)
        if ctx.days_to_exam is not None and 0 < ctx.days_to_exam <= th.exam_approaching_days \
                and risk in (RiskLevel.MEDIUM, RiskLevel.HIGH):
            severity = AlertSeverity.WARNING if risk == RiskLevel.HIGH else AlertSeverity.INFO
            out.append(Candidate("exam_approaching", severity, f"{name} exam in {ctx.days_to_exam} days",
                                 f"{name} is at {risk.value} risk and the exam is on {ctx.exam_date:%d %b}. Your study plan "
                                 "now includes practice sessions for it.",
                                 f"exam_approaching:{sid}:{ctx.exam_date.isoformat()}", sid))
    return out


def persist(
    db: Session, student: StudentProfile, candidates: list[Candidate], th: Thresholds,
    prediction_id: int | None = None, now=None,
) -> list[Alert]:
    now = now or utcnow()
    cooldown_start = now - timedelta(days=th.alert_cooldown_days)
    keys = {c.dedupe_key for c in candidates}
    recent: dict[str, Alert] = {}
    if keys:
        for alert in db.scalars(
            select(Alert).where(Alert.student_id == student.id, Alert.dedupe_key.in_(keys),
                                Alert.created_at >= cooldown_start).order_by(Alert.created_at)
        ):
            recent[alert.dedupe_key] = alert

    fresh: dict[str, Candidate] = {}
    for c in candidates:
        existing = recent.get(c.dedupe_key)
        if existing is not None and c.severity.rank <= AlertSeverity(existing.severity).rank:
            continue
        if c.dedupe_key not in fresh or c.severity.rank > fresh[c.dedupe_key].severity.rank:
            fresh[c.dedupe_key] = c
    ordered = sorted(fresh.values(), key=lambda c: c.severity.rank, reverse=True)[: int(th.max_alerts_per_run)]

    created = []
    for c in ordered:
        alert = Alert(student_id=student.id, alert_type=c.alert_type, severity=c.severity, title=c.title,
                      message=c.message, subject_id=c.subject_id, prediction_id=prediction_id,
                      dedupe_key=c.dedupe_key, details=c.details, created_at=now)
        db.add(alert)
        db.flush()
        queue_alert_notifications(db, student, alert)
        created.append(alert)
    return created
