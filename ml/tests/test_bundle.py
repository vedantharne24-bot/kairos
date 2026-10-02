"""Model loading and prediction behaviour of the trained artifact."""

from pathlib import Path

import numpy as np
import pytest

from kairos_ml.config import MODELS_DIR
from kairos_ml.inference import load_bundle

ARTIFACTS = sorted(MODELS_DIR.glob("*/model.joblib"))
pytestmark = pytest.mark.skipif(not ARTIFACTS, reason="train a model first: python -m kairos_ml.training.train")

TYPICAL = {
    "internal_pct": 65.0,
    "internal_trend": 2.0,
    "attendance_pct": 82.0,
    "assignment_completion_pct": 80.0,
    "study_hours_per_week": 3.0,
    "previous_sem_pct": 64.0,
    "prerequisite_pct": 60.0,
    "lab_pct": 70.0,
    "subject_category": "theory",
}


@pytest.fixture(scope="module")
def bundle():
    return load_bundle(Path(ARTIFACTS[-1]))


def test_metadata_is_complete(bundle):
    meta = bundle.metadata
    for key in ("version", "trained_at", "dataset", "regression", "classification", "interval", "explainability"):
        assert key in meta
    assert meta["regression"]["test"]["mae"] < meta["regression"]["test_baseline_mean"]["mae"]


def test_predictions_are_bounded_and_consistent(bundle):
    result = bundle.predict([TYPICAL]).iloc[0]
    assert 0 <= result.interval_low <= result.predicted_score <= result.interval_high <= 100
    assert 0 <= result.pass_probability <= 1


def test_missing_optional_features_are_handled(bundle):
    row = {k: v for k, v in TYPICAL.items() if k not in ("lab_pct", "prerequisite_pct", "internal_trend")}
    result = bundle.predict([row]).iloc[0]
    assert np.isfinite(result.predicted_score)


def test_stronger_inputs_raise_the_prediction(bundle):
    weak = {**TYPICAL, "internal_pct": 40, "attendance_pct": 60, "study_hours_per_week": 1}
    strong = {**TYPICAL, "internal_pct": 85, "attendance_pct": 92, "study_hours_per_week": 6}
    scores = bundle.predict([weak, TYPICAL, strong])
    assert scores.predicted_score.is_monotonic_increasing
    assert scores.pass_probability.is_monotonic_increasing


def test_explanations_are_additive(bundle):
    explanation = bundle.explain([TYPICAL])[0]
    raw = bundle.predict([TYPICAL]).iloc[0].raw_score
    assert explanation.base_value + sum(explanation.contributions.values()) == pytest.approx(raw, abs=1e-6)
    assert explanation.contributions["internal_pct"] != 0
