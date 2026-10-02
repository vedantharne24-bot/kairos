"""Personalised recommendation engine.

For every subject that needs attention the engine proposes concrete actions and, where the action
changes a model input (study time, assignments, attendance), estimates its effect by re-running
the trained model on a counterfactual copy of the student's own features. Actions the model cannot
quantify (topic revision, past papers, mock tests) carry no impact number rather than an invented one.

Ranking blends subject priority, estimated impact and time-sensitivity; dismissed suggestions are
not repeated for a week (feedback loop).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from app.core.thresholds import Thresholds
from app.ml.feature_builder import SubjectContext
from app.models import StudentProfile
from app.models.enums import RiskLevel

MAX_RECOMMENDATIONS = 10
MAX_PER_SUBJECT = 4
STUDY_HOURS_CAP = 25.0
DEFAULT_TYPE_VALUE = {"revise_topics": 0.35, "practice_pyq": 0.4, "mock_test": 0.45, "consult_faculty": 0.4,
                      "add_missing_data": 0.3, "rate_topics": 0.2, "maintain": 0.05}


@dataclass
class SubjectOutcome:
    ctx: SubjectContext
    score: float
    pass_probability: float
    risk: RiskLevel
    priority: float
    weak_topics: list[str] = field(default_factory=list)
    rated_topic_count: int = 0
    contributions: dict[str, float] | None = None


@dataclass
class Draft:
    subject_id: int | None
    rec_type: str
    title: str
    rationale: str
    steps: list[str]
    estimated_impact: float | None
    effort_minutes_per_week: int | None
    rank_score: float = 0.0
    priority: int = 3


def _round_half(x: float) -> float:
    return math.floor(x * 2 + 0.5) / 2


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def generate(
    student: StudentProfile,
    outcomes: list[SubjectOutcome],
    predict: Callable[[list[dict]], pd.DataFrame],
    th: Thresholds,
    typical_study_hours: float,
    recently_dismissed: set[tuple[str, int | None]],
) -> list[Draft]:
    session = student.session_minutes
    target = student.target_score
    focus = [o for o in outcomes if o.risk != RiskLevel.LOW or o.score < target]
    focus.sort(key=lambda o: o.priority, reverse=True)

    # 1. collect counterfactual scenarios and score them in one batch
    scenarios: list[tuple[str, int, dict[str, Any]]] = []
    study_delta: dict[int, float] = {}
    for o in focus:
        f, sid = o.ctx.features, o.ctx.subject.id
        hours = f.get("study_hours_per_week")
        if hours is not None:
            goal = max(typical_study_hours * (1.6 if o.risk == RiskLevel.HIGH else 1.2),
                       hours + (2.0 if o.risk == RiskLevel.HIGH else 1.0))
            delta = _round_half(min(4.0, max(0.0, goal - hours)))
            if delta >= 0.5 and hours + delta <= STUDY_HOURS_CAP:
                study_delta[sid] = delta
                scenarios.append(("study", sid, {**f, "study_hours_per_week": hours + delta}))
        if o.ctx.pending_assignments > 0:
            scenarios.append(("assignments", sid, {**f, "assignment_completion_pct": 100.0}))
        attendance = f.get("attendance_pct")
        if attendance is not None and attendance < 85 and o.ctx.attendance and (o.ctx.remaining_lectures or 0) > 0:
            attended, held = o.ctx.attendance
            remaining = o.ctx.remaining_lectures or 0
            projected = (attended + remaining) / (held + remaining) * 100
            scenarios.append(("attendance", sid, {**f, "attendance_pct": round(projected, 2)}))

    base_rows = [o.ctx.features for o in outcomes]
    impacts: dict[tuple[str, int], float] = {}
    if scenarios:
        predictions = predict(base_rows + [s[2] for s in scenarios])["predicted_score"].to_numpy()
        base_by_subject = {o.ctx.subject.id: predictions[i] for i, o in enumerate(outcomes)}
        for j, (kind, sid, _) in enumerate(scenarios):
            impacts[(kind, sid)] = float(predictions[len(outcomes) + j] - base_by_subject[sid])

    drafts: list[Draft] = []
    for o in focus:
        f, sid, name = o.ctx.features, o.ctx.subject.id, o.ctx.subject.name
        hours = f.get("study_hours_per_week")
        days = o.ctx.days_to_exam

        if hours is None:
            drafts.append(Draft(sid, "add_missing_data", f"Log your study time for {name}",
                                f"Kairos doesn't know how much you study {name} yet, so the prediction assumes a typical "
                                "amount. Logging sessions (or setting a weekly estimate) makes it more reliable.",
                                ["Open Academic data → Study time", "Log today's session or set your weekly estimate"],
                                None, None))
        elif (impact := impacts.get(("study", sid))) is not None and impact >= 0.3:
            delta = study_delta[sid]
            sessions = max(1, round(delta * 60 / session))
            steps = [f"Add {_plural(sessions, 'extra session')} of about {round(delta * 60 / sessions)} minutes this week"]
            if o.weak_topics:
                steps.append(f"Start with {o.weak_topics[0]}, the topic you rated weakest")
            steps.append("Log each session so Kairos can track the change")
            drafts.append(Draft(
                sid, "increase_study", f"Add {delta:g} h/week of {name} study",
                f"You currently study {name} about {hours:.1f} h/week. The model estimates roughly +{impact:.1f} marks "
                f"if that rises to {hours + delta:.1f} h/week (an estimate from patterns in the data, not a guarantee).",
                steps, round(impact, 1), int(delta * 60)))

        if (impact := impacts.get(("assignments", sid))) is not None:
            pending = o.ctx.pending_assignments
            drafts.append(Draft(
                sid, "complete_assignments", f"Finish {_plural(pending, 'pending assignment')} in {name}",
                f"{o.ctx.assignments[0]} of {o.ctx.assignments[1]} assignments are done. Completing the rest is one of the "
                f"quickest wins available" + (f": the model estimates about +{impact:.1f} marks." if impact >= 0.3 else
                                               ", and it keeps your internal record clean."),
                ["Check the due dates with your teacher or the LMS", "Do the oldest pending assignment first",
                 "Update the assignment count in Academic data when done"],
                round(impact, 1) if impact >= 0.1 else None, pending * 60))

        if (impact := impacts.get(("attendance", sid))) is not None:
            attended, held = o.ctx.attendance
            remaining = o.ctx.remaining_lectures or 0
            projected = (attended + remaining) / (held + remaining) * 100
            rationale = (f"Attendance is {f['attendance_pct']:.0f}% ({attended}/{held}). Attending all ~{remaining} remaining "
                         f"lectures would bring it to about {projected:.0f}%")
            rationale += f"; the model estimates about +{impact:.1f} marks." if impact >= 0.3 else "."
            if f["attendance_pct"] < th.attendance_warning_pct:
                rationale += (f" It is currently below {th.attendance_warning_pct:.0f}% — check your institution's minimum "
                              "attendance rule for exam eligibility.")
            drafts.append(Draft(sid, "improve_attendance", f"Attend every remaining {name} lecture", rationale,
                                ["Treat lectures as fixed slots in your week", "Update attendance after each week"],
                                round(impact, 1) if impact >= 0.1 else None, None))

        if o.weak_topics:
            topics = o.weak_topics[:3]
            drafts.append(Draft(
                sid, "revise_topics", f"Revise {', '.join(topics[:2])}{' and more' if len(topics) > 2 else ''} ({name})",
                f"You rated {_plural(len(o.weak_topics), 'topic')} in {name} as weak. Topic-level revision isn't part of the "
                "prediction model, so there's no mark estimate — but these are the gaps you identified yourself.",
                [f"Revise {t}: summarise it in your own words, then solve 3-5 problems" for t in topics]
                + ["Re-rate your confidence afterwards so the study plan adapts"],
                None, len(topics) * session))
        elif o.rated_topic_count == 0 and o.risk != RiskLevel.LOW:
            drafts.append(Draft(sid, "rate_topics", f"Rate your confidence in {name} topics",
                                "Telling Kairos which units feel weak lets your study plan target specific topics "
                                "instead of the whole syllabus.",
                                ["Open the subject in Academic data", "Mark each unit as weak, okay or strong"], None, 5))

        if days is not None and 0 < days <= 21 and o.risk != RiskLevel.LOW:
            drafts.append(Draft(sid, "practice_pyq", f"Solve previous-year {name} papers",
                                f"Your {name} exam is in {_plural(days, 'day')}. Practising past papers under time limits "
                                "builds exam technique and shows which topics still need work.",
                                ["Collect the last 3 years' papers", "Solve one paper in 3 hours without notes",
                                 "Mark it honestly and list topics where you lost marks"], None, 180))
        if days is not None and 0 < days <= 10 and o.risk == RiskLevel.HIGH:
            drafts.append(Draft(sid, "mock_test", f"Take a full mock test for {name} this week",
                                "With the exam close and this subject at high risk, a full-length timed attempt is the best "
                                "check of readiness.", ["Simulate exam conditions", "Review every mistake the same day"],
                                None, 180))
        internal = f.get("internal_pct")
        if o.risk == RiskLevel.HIGH and internal is not None and internal < 50:
            drafts.append(Draft(sid, "consult_faculty", f"Ask your {name} teacher for help",
                                f"Internal marks of {internal:.0f}% suggest some concepts haven't clicked yet. A short "
                                "doubt-clearing session can save hours of solo struggle.",
                                ["Write down 3-5 specific doubts", "Ask after class or during office hours"], None, 30))

    drafts += _rebalance(student, outcomes, study_delta, predict, typical_study_hours)

    if not focus and outcomes:
        best = max(outcomes, key=lambda o: o.score)
        drafts.append(Draft(best.ctx.subject.id, "maintain", "Keep your current routine — you're on track",
                            f"Every subject is currently low risk; {best.ctx.subject.name} is your strongest at about "
                            f"{best.score:.0f}/100. Keep logging data so Kairos can warn you early if anything slips.",
                            ["Keep attending lectures and submitting assignments on time",
                             "Update your data weekly"], None, None))

    priority_by_subject = {o.ctx.subject.id: o.priority for o in outcomes}
    for d in drafts:
        subject_priority = priority_by_subject.get(d.subject_id, 30) / 100
        value = min(1.0, d.estimated_impact / 6) if d.estimated_impact is not None else DEFAULT_TYPE_VALUE.get(d.rec_type, 0.3)
        time_sensitive = 1.0 if d.rec_type in ("practice_pyq", "mock_test", "improve_attendance") else 0.4
        d.rank_score = 0.55 * subject_priority + 0.35 * value + 0.10 * time_sensitive
        d.priority = 1 if d.rank_score >= 0.6 else 2 if d.rank_score >= 0.45 else 3 if d.rank_score >= 0.3 else 4 if d.rank_score >= 0.2 else 5

    drafts = [d for d in drafts if (d.rec_type, d.subject_id) not in recently_dismissed]
    drafts.sort(key=lambda d: d.rank_score, reverse=True)
    selected, per_subject = [], {}
    for d in drafts:
        if per_subject.get(d.subject_id, 0) >= MAX_PER_SUBJECT:
            continue
        per_subject[d.subject_id] = per_subject.get(d.subject_id, 0) + 1
        selected.append(d)
        if len(selected) >= MAX_RECOMMENDATIONS:
            break
    return selected


def _rebalance(
    student: StudentProfile,
    outcomes: list[SubjectOutcome],
    study_delta: dict[int, float],
    predict: Callable[[list[dict]], pd.DataFrame],
    typical_study_hours: float,
) -> list[Draft]:
    """If extra study time doesn't fit the student's weekly budget, suggest moving time from a safe subject."""
    current_total = sum(o.ctx.features.get("study_hours_per_week") or 0 for o in outcomes)
    needed = sum(study_delta.values())
    slack = student.weekly_study_hours_available - current_total
    if needed <= 0 or slack >= needed:
        return []
    donors = [o for o in outcomes if o.risk == RiskLevel.LOW and o.score >= student.target_score + 5
              and (o.ctx.features.get("study_hours_per_week") or 0) > typical_study_hours]
    receivers = sorted((o for o in outcomes if o.ctx.subject.id in study_delta), key=lambda o: o.priority, reverse=True)
    if not donors or not receivers:
        return []
    donor = max(donors, key=lambda o: o.score)
    receiver = receivers[0]
    d_f, r_f = donor.ctx.features, receiver.ctx.features
    rows = [d_f, {**d_f, "study_hours_per_week": d_f["study_hours_per_week"] - 1},
            r_f, {**r_f, "study_hours_per_week": r_f["study_hours_per_week"] + 1}]
    scores = predict(rows)["predicted_score"].to_numpy()
    cost, gain = float(scores[0] - scores[1]), float(scores[3] - scores[2])
    if gain <= cost:
        return []
    return [Draft(
        receiver.ctx.subject.id, "rebalance_time",
        f"Shift 1 h/week from {donor.ctx.subject.name} to {receiver.ctx.subject.name}",
        f"Your weekly study budget ({student.weekly_study_hours_available:g} h) is already mostly used. "
        f"{donor.ctx.subject.name} is comfortably on track (about {donor.score:.0f}/100); the model estimates "
        f"−{cost:.1f} marks there but +{gain:.1f} in {receiver.ctx.subject.name}.",
        [f"Move one {donor.ctx.subject.name} session to {receiver.ctx.subject.name}",
         "Keep at least one weekly touch-point for the stronger subject"],
        round(gain - cost, 1), 0,
    )]
