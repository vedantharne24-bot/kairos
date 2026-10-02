"""Model transparency endpoints and the public, stateless live demo."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.analytics.subject_analysis import subject_risk
from app.core.errors import NotFoundError
from app.core.rate_limit import demo_limiter
from app.core.thresholds import Thresholds
from app.ml import narrative
from app.ml.registry import registry
from app.schemas.prediction import FactorOut

router = APIRouter(prefix="/ml", tags=["ml"])


class DemoPredictIn(BaseModel):
    internal_pct: float = Field(ge=0, le=100)
    attendance_pct: float = Field(ge=0, le=100)
    assignment_completion_pct: float = Field(ge=0, le=100)
    study_hours_per_week: float = Field(ge=0, le=25)
    previous_sem_pct: float | None = Field(default=None, ge=0, le=100)
    prerequisite_pct: float | None = Field(default=None, ge=0, le=100)
    lab_pct: float | None = Field(default=None, ge=0, le=100)
    internal_trend: float | None = Field(default=None, ge=-100, le=100)
    subject_category: Literal["theory", "programming", "mathematical"] = "theory"
    explain: bool = True


class DemoPredictOut(BaseModel):
    predicted_score: float
    interval_low: float
    interval_high: float
    pass_probability: float
    risk_level: str
    base_value: float | None
    factors: list[FactorOut]
    model_version: str
    disclaimer: str


@router.post("/demo-predict", response_model=DemoPredictOut)
def demo_predict(data: DemoPredictIn, request: Request):
    """Run the real model on hypothetical inputs (landing-page playground). Nothing is stored."""
    demo_limiter.hit(request.client.host if request.client else "anon")
    features = data.model_dump(exclude={"explain"})
    result = registry.predict([features]).iloc[0]
    score, p = float(result.predicted_score), float(result.pass_probability)
    factors, base = [], None
    if data.explain:
        explanation = registry.explain([features])[0]
        base = round(explanation.base_value, 2)
        factors = narrative.factor_items(features, explanation.contributions,
                                         {"typical_study_hours": registry.reference_value("study_hours_per_week", 50)})
    return DemoPredictOut(
        predicted_score=round(score, 1), interval_low=round(float(result.interval_low), 1),
        interval_high=round(float(result.interval_high), 1), pass_probability=round(p, 4),
        risk_level=subject_risk(score, p, Thresholds.defaults()).value, base_value=base, factors=factors,
        model_version=registry.bundle.version,
        disclaimer="Demo on hypothetical inputs. Trained on synthetic data; an estimate, not a guarantee.",
    )


@router.get("/model-card")
def model_card() -> dict[str, Any]:
    """Model card: data, selection, metrics, calibration, explainability and limitations."""
    meta = registry.bundle.metadata
    if not meta:
        raise NotFoundError("Model metadata unavailable.")
    dataset = {k: v for k, v in meta["dataset"].items() if k != "path"}
    return {
        "version": meta["version"],
        "trained_at": meta["trained_at"],
        "dataset": dataset,
        "pass_mark": meta["pass_mark"],
        "features": meta["features"],
        "regression": {k: meta["regression"][k] for k in ("selected", "tuned_params", "cv_results", "test",
                                                          "test_baseline_mean", "test_by_category")},
        "classification": {k: meta["classification"][k] for k in (
            "selected", "tuned_params", "cv_results", "calibration_method", "test", "calibration_bins",
            "regression_classifier_agreement")},
        "interval": meta["interval"],
        "explainability": {k: meta["explainability"][k] for k in (
            "method", "background_rows", "global_importance", "partial_dependence", "additivity_max_error")},
        "data_quality": {"cleaning": meta["data_quality"]["cleaning"]},
        "limitations": [
            "Trained on a synthetic dataset for development; metrics do not describe any real student population.",
            "Study hours are partly self-reported and can be inaccurate.",
            "Each subject is predicted independently.",
            "Contributions are associations learned from data, not causal effects.",
            "Retrain and recalibrate on institutional data each semester before relying on it.",
        ],
    }
