"""Risk engine and weak-subject analysis.

Risk levels come from the model's outputs and configurable thresholds. Priority combines several
signals (not a single sort key) so the subject that most deserves attention comes first:

    priority = 100 x (0.40 * fail risk            1 - P(pass)
                    + 0.25 * gap to target        how far below the student's own target
                    + 0.15 * exam urgency         closer exams matter more
                    + 0.10 * controllable deficits attendance / assignments / study time / weak topics
                    + 0.10 * credit weight)        higher-credit subjects affect CGPA more
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.thresholds import Thresholds
from app.ml.feature_builder import SubjectContext
from app.models.enums import RiskLevel
from kairos_ml.features import SPEC_BY_NAME

PRIORITY_WEIGHTS = {"fail_risk": 0.40, "gap": 0.25, "urgency": 0.15, "controllable": 0.10, "credits": 0.10}
LOW_INTERNAL_PCT = 50
DECLINING_TREND_PTS = -5
WEAK_PREREQUISITE_PCT = 50
WEAK_TOPIC_CONFIDENCE = 2


def subject_risk(score: float, pass_probability: float, th: Thresholds) -> RiskLevel:
    if pass_probability < th.risk_high_max_pass_probability or score < th.risk_high_max_score:
        return RiskLevel.HIGH
    if pass_probability < th.risk_medium_max_pass_probability or score < th.risk_medium_max_score:
        return RiskLevel.MEDIUM
    return RiskLevel.LOW


def overall_risk(risks: list[RiskLevel], all_pass_probability: float, overall_score: float, th: Thresholds) -> RiskLevel:
    highs = sum(r == RiskLevel.HIGH for r in risks)
    if all_pass_probability < th.overall_high_max_all_pass_probability or highs >= 2 \
            or overall_score < th.risk_high_max_score:
        return RiskLevel.HIGH
    if all_pass_probability < th.overall_medium_max_all_pass_probability or any(r != RiskLevel.LOW for r in risks):
        return RiskLevel.MEDIUM
    return RiskLevel.LOW


def urgency(days_to_exam: int | None) -> float:
    if days_to_exam is None:
        return 0.5
    if days_to_exam <= 7:
        return 1.0
    return max(0.2, 1 - (days_to_exam - 7) / 56)


@dataclass
class SubjectAssessment:
    priority: float
    flags: list[dict[str, Any]]


def assess_subject(
    ctx: SubjectContext,
    score: float,
    pass_probability: float,
    target_score: int,
    max_credits: int,
    weak_topics: list[str],
    typical_study_hours: float | None,
    contributions: dict[str, float] | None,
    th: Thresholds,
) -> SubjectAssessment:
    f = ctx.features
    flags: list[dict[str, Any]] = []
    deficits = 0

    attendance = f.get("attendance_pct")
    if attendance is not None and attendance < th.attendance_warning_pct:
        deficits += 1
        attended, held = ctx.attendance or (0, 0)
        flags.append({"code": "low_attendance", "severity": "critical" if attendance < th.attendance_critical_pct else "warning",
                      "label": f"Attendance below {th.attendance_warning_pct:.0f}%",
                      "detail": f"{attended} of {held} lectures attended ({attendance:.0f}%)."})
    if ctx.pending_assignments > 0:
        deficits += 1
        done, total = ctx.assignments or (0, 0)
        flags.append({"code": "pending_assignments", "severity": "warning",
                      "label": f"{ctx.pending_assignments} pending assignment{'s' if ctx.pending_assignments > 1 else ''}",
                      "detail": f"{done} of {total} assignments completed."})
    internal = f.get("internal_pct")
    if internal is not None and internal < LOW_INTERNAL_PCT:
        flags.append({"code": "low_internal", "severity": "warning", "label": "Low internal marks",
                      "detail": f"Internal assessments average {internal:.0f}%, below {LOW_INTERNAL_PCT}%."})
    trend = f.get("internal_trend")
    if trend is not None and trend <= DECLINING_TREND_PTS:
        flags.append({"code": "declining_internal", "severity": "warning", "label": "Internal marks declining",
                      "detail": f"Your latest assessment is {abs(trend):.0f} points below your first."})
    hours = f.get("study_hours_per_week")
    if hours is not None and typical_study_hours is not None and hours < typical_study_hours:
        deficits += 1
        flags.append({"code": "low_study_time", "severity": "info", "label": "Study time below typical",
                      "detail": f"{hours:.1f} h/week vs a typical {typical_study_hours:.1f} h/week."})
    prerequisite = f.get("prerequisite_pct")
    if prerequisite is not None and prerequisite < WEAK_PREREQUISITE_PCT:
        flags.append({"code": "weak_prerequisite", "severity": "info", "label": "Weak prerequisite foundation",
                      "detail": f"Prerequisite subject result was {prerequisite:.0f}%."})
    if weak_topics:
        deficits += 1
        flags.append({"code": "weak_topics", "severity": "info",
                      "label": f"{len(weak_topics)} topic{'s' if len(weak_topics) > 1 else ''} marked weak",
                      "detail": ", ".join(weak_topics[:4]) + ("…" if len(weak_topics) > 4 else "")})
    if ctx.days_to_exam is not None and 0 <= ctx.days_to_exam <= th.exam_approaching_days:
        flags.append({"code": "exam_soon", "severity": "info", "label": f"Exam in {ctx.days_to_exam} days",
                      "detail": f"Scheduled on {ctx.exam_date.isoformat()}."})
    missing = [k for k in ("internal_pct", "attendance_pct", "assignment_completion_pct", "study_hours_per_week")
               if f.get(k) is None]
    if missing:
        flags.append({"code": "missing_data", "severity": "info", "label": "Some data missing",
                      "detail": "Add " + ", ".join(m.replace("_pct", "").replace("_", " ") for m in missing)
                                + " to make this prediction more reliable."})
    if contributions:
        covered = {"low_attendance": "attendance_pct", "pending_assignments": "assignment_completion_pct",
                   "low_internal": "internal_pct", "low_study_time": "study_hours_per_week",
                   "weak_prerequisite": "prerequisite_pct", "declining_internal": "internal_trend"}
        already = {covered[fl["code"]] for fl in flags if fl["code"] in covered}
        worst = min(contributions.items(), key=lambda kv: kv[1])
        if worst[1] <= -1.5 and worst[0] not in already and worst[0] != "subject_category" \
                and f.get(worst[0]) is not None:
            flags.append({"code": "model_factor", "severity": "info",
                          "label": f"{SPEC_BY_NAME[worst[0]].label} lowers this prediction",
                          "detail": f"Contributes {worst[1]:.1f} marks relative to a typical student."})

    gap = max(0.0, min(1.0, (target_score - score) / max(target_score, 1)))
    components = {
        "fail_risk": 1 - pass_probability,
        "gap": gap,
        "urgency": urgency(ctx.days_to_exam),
        "controllable": min(1.0, deficits / 4),
        "credits": ctx.subject.credits / max(max_credits, 1),
    }
    priority = 100 * sum(PRIORITY_WEIGHTS[k] * v for k, v in components.items())
    return SubjectAssessment(priority=round(priority, 1), flags=flags)
