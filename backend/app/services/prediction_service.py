"""Prediction lifecycle: run, persist, compare, explain, recalculate on meaningful change.

    stored academic data --(feature_builder)--> features --(model bundle)--> scores, P(pass), intervals
        --(SHAP)--> explanations --(risk engine)--> risk + priority + flags
        --> recommendations --> early-warning alerts --> achievements
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.analytics.subject_analysis import assess_subject, overall_risk, subject_risk
from app.core.errors import DomainValidationError, NotFoundError
from app.core.thresholds import Thresholds
from app.core.time import local_today, utcnow
from app.ml import narrative
from app.ml.feature_builder import SubjectContext, build_contexts
from app.ml.registry import registry
from app.models import (
    Prediction,
    PredictionExplanation,
    Recommendation,
    StudentProfile,
    SubjectPrediction,
    Topic,
    TopicRating,
)
from app.models.enums import PredictionTrigger, RecommendationStatus, Reliability, RiskLevel
from app.recommendations import engine as rec_engine
from app.services import achievement_service, alert_service
from app.services.notification_service import deliver_pending
from app.services.settings_service import get_thresholds
from kairos_ml.features import FEATURE_NAMES

log = logging.getLogger("kairos.predictions")

DISCLAIMER = ("AI-generated estimate based on the academic data available today. It is not a guarantee of your "
              "exam result — your actions from here can change it.")
COALESCIBLE = {PredictionTrigger.MANUAL, PredictionTrigger.DATA_CHANGE}

CHANGE_RULES = {
    "internal_pct": "change_internal_pct",
    "internal_trend": "change_internal_pct",
    "attendance_pct": "change_attendance_pct",
    "assignment_completion_pct": "change_assignment_pct",
    "study_hours_per_week": "change_study_hours",
    "previous_sem_pct": "change_other_pct",
    "prerequisite_pct": "change_other_pct",
    "lab_pct": "change_other_pct",
}


@dataclass
class RecalcResult:
    triggered: bool
    prediction_id: int | None
    changes: list[str] = field(default_factory=list)


def model_inputs(snapshot: dict[str, Any]) -> dict[str, Any]:
    return {name: snapshot.get(name) for name in FEATURE_NAMES}


# --- queries -------------------------------------------------------------------------------
def _prediction_query(student_id: int):
    return (select(Prediction).where(Prediction.student_id == student_id, Prediction.is_superseded.is_(False))
            .options(selectinload(Prediction.subjects).selectinload(SubjectPrediction.explanations)))


def latest_prediction(db: Session, student_id: int) -> Prediction | None:
    return db.scalars(_prediction_query(student_id).order_by(Prediction.created_at.desc(), Prediction.id.desc())
                      .limit(1)).first()


def previous_prediction(db: Session, student_id: int, current: Prediction) -> Prediction | None:
    return db.scalars(
        _prediction_query(student_id).where(Prediction.created_at <= current.created_at, Prediction.id != current.id)
        .order_by(Prediction.created_at.desc(), Prediction.id.desc()).limit(1)
    ).first()


def get_prediction(db: Session, student_id: int, prediction_id: int) -> Prediction:
    prediction = db.scalars(
        select(Prediction).where(Prediction.id == prediction_id, Prediction.student_id == student_id)
        .options(selectinload(Prediction.subjects).selectinload(SubjectPrediction.explanations))
    ).first()
    if prediction is None:
        raise NotFoundError("Prediction not found.")
    return prediction


def topic_signals(db: Session, student_id: int, subject_ids: list[int]) -> dict[int, tuple[list[str], int]]:
    """Per subject: (names of topics rated weak, number of rated topics)."""
    weak: dict[int, list[str]] = defaultdict(list)
    rated: dict[int, int] = defaultdict(int)
    rows = db.execute(
        select(Topic.subject_id, Topic.name, TopicRating.confidence)
        .join(TopicRating, TopicRating.topic_id == Topic.id)
        .where(TopicRating.student_id == student_id, Topic.subject_id.in_(subject_ids))
        .order_by(TopicRating.confidence, Topic.position)
    )
    for subject_id, name, confidence in rows:
        rated[subject_id] += 1
        if confidence <= 2:
            weak[subject_id].append(name)
    return {sid: (weak[sid], rated[sid]) for sid in subject_ids}


# --- running a prediction -------------------------------------------------------------------
def _reliability(contexts: list[SubjectContext]) -> tuple[float, Reliability]:
    completeness = sum(c.completeness for c in contexts) / len(contexts)
    with_internals = all(c.assessments for c in contexts)
    if completeness >= 0.95 and with_internals:
        return completeness, Reliability.HIGH
    if completeness >= 0.75:
        return completeness, Reliability.MODERATE
    return completeness, Reliability.LOW


def run_prediction(
    db: Session,
    student: StudentProfile,
    trigger: PredictionTrigger,
    *,
    as_of: date | None = None,
    now: datetime | None = None,
    contexts: list[SubjectContext] | None = None,
    explain: bool = True,
    with_recommendations: bool = True,
    with_alerts: bool = True,
    commit: bool = True,
) -> Prediction:
    th = get_thresholds(db)
    as_of = as_of or local_today()
    now = now or utcnow()
    contexts = contexts if contexts is not None else build_contexts(db, student, as_of)
    if not contexts:
        raise DomainValidationError("Add at least one subject before generating a prediction.")

    rows = [c.features for c in contexts]
    results = registry.predict(rows)
    explanations = registry.explain(rows) if explain else [None] * len(rows)
    topics = topic_signals(db, student.id, [c.subject.id for c in contexts])
    typical_hours = registry.reference_value("study_hours_per_week", 50)
    max_credits = max(c.subject.credits for c in contexts)

    subject_rows: list[SubjectPrediction] = []
    outcomes: list[rec_engine.SubjectOutcome] = []
    for ctx, (_, result), explanation in zip(contexts, results.iterrows(), explanations):
        score, p = float(result.predicted_score), float(result.pass_probability)
        risk = subject_risk(score, p, th)
        weak_topics, rated = topics[ctx.subject.id]
        contributions = explanation.contributions if explanation else None
        assessment = assess_subject(ctx, score, p, student.target_score, max_credits, weak_topics, typical_hours,
                                    contributions, th)
        sp = SubjectPrediction(
            subject_id=ctx.subject.id, subject=ctx.subject, predicted_score=round(score, 2),
            interval_low=round(float(result.interval_low), 2), interval_high=round(float(result.interval_high), 2),
            pass_probability=round(p, 4), risk_level=risk, priority_score=assessment.priority, priority_rank=0,
            base_value=explanation.base_value if explanation else None, data_completeness=ctx.completeness,
            features=ctx.snapshot(), flags=assessment.flags,
        )
        if explanation:
            ordered = sorted(explanation.contributions.items(), key=lambda kv: abs(kv[1]), reverse=True)
            sp.explanations = [
                PredictionExplanation(feature=name, value=_numeric(ctx.features.get(name)), contribution=round(value, 4),
                                      rank=i + 1)
                for i, (name, value) in enumerate(ordered)
            ]
        subject_rows.append(sp)
        outcomes.append(rec_engine.SubjectOutcome(ctx, score, p, risk, assessment.priority, weak_topics, rated,
                                                  contributions))

    for rank, sp in enumerate(sorted(subject_rows, key=lambda s: s.priority_score, reverse=True), start=1):
        sp.priority_rank = rank

    weights = [c.subject.credits for c in contexts]
    total_weight = sum(weights)
    overall = sum(w * s.predicted_score for w, s in zip(weights, subject_rows)) / total_weight
    low = sum(w * s.interval_low for w, s in zip(weights, subject_rows)) / total_weight
    high = sum(w * s.interval_high for w, s in zip(weights, subject_rows)) / total_weight
    all_pass = math.prod(s.pass_probability for s in subject_rows)
    completeness, reliability = _reliability(contexts)

    previous = latest_prediction(db, student.id)
    if (previous is not None and trigger in COALESCIBLE and previous.trigger in COALESCIBLE
            and now - previous.created_at < timedelta(minutes=th.recalc_coalesce_minutes)):
        previous.is_superseded = True
        db.flush()
        previous = latest_prediction(db, student.id)

    prediction = Prediction(
        student_id=student.id, model_version_id=registry.version_id, overall_score=round(overall, 2),
        interval_low=round(low, 2), interval_high=round(high, 2), pass_probability=round(all_pass, 4),
        risk_level=overall_risk([s.risk_level for s in subject_rows], all_pass, overall, th),
        reliability=reliability, data_completeness=round(completeness, 3), trigger=trigger,
        input_hash=hashlib.sha256(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest(),
        created_at=now, subjects=subject_rows,
    )
    db.add(prediction)
    db.flush()

    advice: dict[int, str] = {}
    if with_recommendations:
        drafts = _refresh_recommendations(db, student, prediction, outcomes, th, typical_hours or 3.0, now)
        for d in drafts:
            if d.subject_id is not None and d.subject_id not in advice:
                advice[d.subject_id] = f"Next best action: {d.title[0].lower()}{d.title[1:]}."
    if with_alerts:
        candidates = alert_service.prediction_candidates(prediction, previous, contexts, th, advice)
        alert_service.persist(db, student, candidates, th, prediction_id=prediction.id, now=now)
    achievement_service.after_prediction(db, student, prediction, previous, contexts, when=now)
    if commit:
        db.commit()
        deliver_pending(db)
    log.info("Prediction %s for student %s: %.1f (%s, trigger=%s)", prediction.id, student.id,
             prediction.overall_score, prediction.risk_level.value, trigger.value)
    return prediction


def _numeric(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _refresh_recommendations(
    db: Session, student: StudentProfile, prediction: Prediction, outcomes: list[rec_engine.SubjectOutcome],
    th: Thresholds, typical_hours: float, now: datetime,
) -> list[rec_engine.Draft]:
    dismissed = {
        (rec_type, subject_id) for rec_type, subject_id in db.execute(
            select(Recommendation.rec_type, Recommendation.subject_id).where(
                Recommendation.student_id == student.id, Recommendation.status == RecommendationStatus.DISMISSED,
                Recommendation.updated_at >= now - timedelta(days=7))
        )
    }
    drafts = rec_engine.generate(student, outcomes, registry.predict, th, typical_hours, dismissed)
    db.execute(update(Recommendation).where(Recommendation.student_id == student.id,
                                            Recommendation.status == RecommendationStatus.ACTIVE)
               .values(status=RecommendationStatus.EXPIRED, updated_at=now))
    for d in drafts:
        db.add(Recommendation(
            student_id=student.id, prediction_id=prediction.id, subject_id=d.subject_id, rec_type=d.rec_type,
            title=d.title, rationale=d.rationale, steps=d.steps, estimated_impact=d.estimated_impact,
            priority=d.priority, effort_minutes_per_week=d.effort_minutes_per_week, created_at=now, updated_at=now,
        ))
    return drafts


# --- meaningful-change detection --------------------------------------------------------------
def detect_changes(latest: Prediction | None, contexts: list[SubjectContext], th: Thresholds) -> list[str]:
    if latest is None:
        return ["first prediction"]
    previous = {sp.subject_id: sp.features for sp in latest.subjects}
    current = {c.subject.id: c for c in contexts}
    if set(previous) != set(current):
        return ["subjects changed"]
    changes = []
    for subject_id, ctx in current.items():
        before = previous[subject_id]
        for feature, rule in CHANGE_RULES.items():
            old, new = before.get(feature), ctx.features.get(feature)
            if old is None and new is None:
                continue
            if (old is None) != (new is None) or abs(float(new) - float(old)) >= getattr(th, rule):
                changes.append(f"{ctx.subject.name}: {feature.replace('_pct', '').replace('_', ' ')}")
    return changes


def maybe_recalculate(db: Session, student: StudentProfile) -> RecalcResult:
    """Called after academic data changes. Recalculates only when the change is meaningful."""
    if student.onboarding_completed_at is None:
        return RecalcResult(False, None)
    if not registry.is_loaded:
        return RecalcResult(False, None, ["model unavailable"])
    contexts = build_contexts(db, student, local_today())
    if not contexts:
        return RecalcResult(False, None)
    latest = latest_prediction(db, student.id)
    changes = detect_changes(latest, contexts, get_thresholds(db))
    if not changes:
        return RecalcResult(False, latest.id if latest else None)
    prediction = run_prediction(db, student, PredictionTrigger.DATA_CHANGE, contexts=contexts)
    return RecalcResult(True, prediction.id, changes[:6])


# --- explanations & presentation --------------------------------------------------------------
def ensure_explanations(db: Session, prediction: Prediction) -> None:
    """Explanations for bulk/backfilled predictions are computed on first view (same model only)."""
    missing = [sp for sp in prediction.subjects if not sp.explanations]
    if not missing or not registry.is_loaded or prediction.model_version_id != registry.version_id:
        return
    results = registry.explain([model_inputs(sp.features) for sp in missing])
    for sp, explanation in zip(missing, results):
        sp.base_value = explanation.base_value
        ordered = sorted(explanation.contributions.items(), key=lambda kv: abs(kv[1]), reverse=True)
        sp.explanations = [
            PredictionExplanation(feature=name, value=_numeric(sp.features.get(name)), contribution=round(v, 4), rank=i + 1)
            for i, (name, v) in enumerate(ordered)
        ]
    db.commit()


def _factor_context(snapshot: dict[str, Any], th: Thresholds, typical: float | None) -> dict[str, Any]:
    previous_minutes = snapshot.get("_study_minutes_prev_21d") or 0
    return {
        "attendance_threshold": th.attendance_warning_pct,
        "typical_study_hours": typical,
        "pending_assignments": snapshot.get("_pending_assignments", 0),
        "own_previous_weekly_hours": previous_minutes / 60 / 3 if snapshot.get("_has_study_logs") and previous_minutes else None,
    }


def subject_metrics(snapshot: dict[str, Any]) -> dict[str, Any]:
    attendance = snapshot.get("_attendance") or [None, None]
    assignments = snapshot.get("_assignments") or [None, None]
    return {
        "internal_pct": snapshot.get("internal_pct"),
        "internal_trend": snapshot.get("internal_trend"),
        "attendance_pct": snapshot.get("attendance_pct"),
        "lectures_attended": attendance[0],
        "lectures_held": attendance[1],
        "assignment_completion_pct": snapshot.get("assignment_completion_pct"),
        "assignments_completed": assignments[0],
        "assignments_total": assignments[1],
        "study_hours_per_week": snapshot.get("study_hours_per_week"),
        "study_source": snapshot.get("_study_source"),
        "lab_pct": snapshot.get("lab_pct"),
        "previous_sem_pct": snapshot.get("previous_sem_pct"),
        "prerequisite_pct": snapshot.get("prerequisite_pct"),
        "days_to_exam": snapshot.get("_days_to_exam"),
        "remaining_lectures": snapshot.get("_remaining_lectures"),
        "assessments_count": snapshot.get("_assessments", 0),
    }


def prediction_detail(db: Session, student: StudentProfile, prediction: Prediction) -> dict[str, Any]:
    ensure_explanations(db, prediction)
    th = get_thresholds(db)
    typical = registry.reference_value("study_hours_per_week", 50) if registry.is_loaded else None
    previous = previous_prediction(db, student.id, prediction)
    previous_by_subject = {sp.subject_id: sp for sp in previous.subjects} if previous else {}
    class_subjects = {ss.subject_id: ss.class_subject for ss in student.subjects}

    subjects, aggregate, base_total = [], defaultdict(float), 0.0
    strongest_subject: dict[str, tuple[float, str]] = {}
    total_weight = sum(sp.subject.credits for sp in prediction.subjects) or 1
    for sp in sorted(prediction.subjects, key=lambda s: s.priority_rank):
        contributions = {e.feature: e.contribution for e in sp.explanations}
        factors = narrative.factor_items(sp.features, contributions, _factor_context(sp.features, th, typical)) \
            if contributions else []
        weight = sp.subject.credits / total_weight
        for item in factors:
            aggregate[item["feature"]] += weight * item["contribution"]
            effect = weight * item["contribution"]
            if item["feature"] not in strongest_subject or abs(effect) > abs(strongest_subject[item["feature"]][0]):
                strongest_subject[item["feature"]] = (effect, sp.subject.name)
        if sp.base_value is not None:
            base_total += weight * sp.base_value
        prev = previous_by_subject.get(sp.subject_id)
        class_subject = class_subjects.get(sp.subject_id)
        subjects.append({
            "subject": {"id": sp.subject.id, "code": sp.subject.code, "name": sp.subject.name,
                        "category": sp.subject.category.value, "credits": sp.subject.credits, "has_lab": sp.subject.has_lab},
            "predicted_score": sp.predicted_score,
            "interval_low": sp.interval_low,
            "interval_high": sp.interval_high,
            "pass_probability": sp.pass_probability,
            "risk_level": sp.risk_level.value,
            "priority_score": sp.priority_score,
            "priority_rank": sp.priority_rank,
            "change": round(sp.predicted_score - prev.predicted_score, 2) if prev else None,
            "previous_risk_level": prev.risk_level.value if prev else None,
            "data_completeness": sp.data_completeness,
            "metrics": subject_metrics(sp.features),
            "flags": sp.flags,
            "exam_date": class_subject.exam_date.isoformat() if class_subject and class_subject.exam_date else None,
            "explanation": {"base_value": round(sp.base_value, 2), "factors": factors} if factors and sp.base_value is not None else None,
        })

    overall_factors = []
    labels = {}
    for s in subjects:
        for f in (s["explanation"] or {}).get("factors", []):
            labels[f["feature"]] = f["label"]
    for feature, value in sorted(aggregate.items(), key=lambda kv: abs(kv[1]), reverse=True):
        direction = "neutral" if abs(value) < narrative.NEUTRAL_BAND else ("positive" if value > 0 else "negative")
        where = strongest_subject.get(feature, (0, None))[1]
        label = labels.get(feature, feature)
        if direction == "positive":
            sentence = f"Lifts your overall prediction by about {value:.1f} marks — most in {where}."
        elif direction == "negative":
            sentence = f"Lowers your overall prediction by about {abs(value):.1f} marks — most in {where}."
        else:
            sentence = "Little overall effect right now."
        overall_factors.append({"feature": feature, "label": label, "contribution": round(value, 2),
                                "direction": direction, "sentence": sentence, "most_affected_subject": where})

    weak = [s for s in subjects if s["risk_level"] != RiskLevel.LOW.value or s["predicted_score"] < student.target_score - 5]
    strong = sorted([s for s in subjects if s["risk_level"] == RiskLevel.LOW.value and s["predicted_score"] >= student.target_score],
                    key=lambda s: s["predicted_score"], reverse=True)
    top_positive = next((f for f in overall_factors if f["direction"] == "positive"), None)
    top_negative = next((f for f in overall_factors if f["direction"] == "negative"), None)
    return {
        "id": prediction.id,
        "created_at": prediction.created_at,
        "trigger": prediction.trigger.value,
        "model_version": prediction.model_version.version,
        "overall": {
            "score": prediction.overall_score,
            "interval_low": prediction.interval_low,
            "interval_high": prediction.interval_high,
            "pass_probability": prediction.pass_probability,
            "risk_level": prediction.risk_level.value,
            "reliability": prediction.reliability.value,
            "data_completeness": prediction.data_completeness,
            "base_value": round(base_total, 2) if overall_factors else None,
            "target_score": student.target_score,
        },
        "change": {
            "previous_id": previous.id,
            "previous_score": previous.overall_score,
            "delta": round(prediction.overall_score - previous.overall_score, 2),
            "previous_risk_level": previous.risk_level.value,
            "previous_created_at": previous.created_at,
        } if previous else None,
        "summary": narrative.overall_summary(
            prediction.overall_score, prediction.interval_low, prediction.interval_high, top_positive, top_negative,
            weak[0]["subject"]["name"] if weak else None,
        ),
        "factors": overall_factors,
        "subjects": subjects,
        "weak_subject_ids": [s["subject"]["id"] for s in weak],
        "strong_subject_ids": [s["subject"]["id"] for s in strong],
        "disclaimer": DISCLAIMER,
    }


def prediction_history(db: Session, student_id: int, limit: int = 30) -> list[dict[str, Any]]:
    predictions = list(db.scalars(
        _prediction_query(student_id).order_by(Prediction.created_at.desc()).limit(limit)
    ))
    return [
        {
            "id": p.id, "created_at": p.created_at, "trigger": p.trigger.value, "overall_score": p.overall_score,
            "interval_low": p.interval_low, "interval_high": p.interval_high, "pass_probability": p.pass_probability,
            "risk_level": p.risk_level.value,
            "subjects": [{"subject_id": sp.subject_id, "code": sp.subject.code, "name": sp.subject.name,
                          "predicted_score": sp.predicted_score, "risk_level": sp.risk_level.value}
                         for sp in p.subjects],
        }
        for p in reversed(predictions)
    ]


def what_if(db: Session, student: StudentProfile, subject_id: int, changes: dict[str, float]) -> dict[str, Any]:
    contexts = build_contexts(db, student, local_today())
    ctx = next((c for c in contexts if c.subject.id == subject_id), None)
    if ctx is None:
        raise NotFoundError("You are not enrolled in that subject.")
    th = get_thresholds(db)
    scenario = {**ctx.features, **{k: v for k, v in changes.items() if v is not None}}
    results = registry.predict([ctx.features, scenario])

    def view(row) -> dict[str, Any]:
        score, p = float(row.predicted_score), float(row.pass_probability)
        return {"predicted_score": round(score, 2), "interval_low": round(float(row.interval_low), 2),
                "interval_high": round(float(row.interval_high), 2), "pass_probability": round(p, 4),
                "risk_level": subject_risk(score, p, th).value}

    baseline, modified = view(results.iloc[0]), view(results.iloc[1])
    return {
        "subject_id": subject_id,
        "inputs": {k: ctx.features.get(k) for k in changes},
        "scenario_inputs": {k: scenario.get(k) for k in changes},
        "baseline": baseline,
        "scenario": modified,
        "delta": round(modified["predicted_score"] - baseline["predicted_score"], 2),
        "note": "Model estimate of how the prediction responds to these inputs, holding everything else fixed. "
                "It reflects patterns in the training data, not a guaranteed cause-and-effect.",
    }
