"""The feature contract shared by training and serving.

Every consumer (training pipeline, backend feature builder, public demo endpoint) builds model
inputs through this module, so the model always sees the same columns, units and dtypes.
The final examination score is the *target* and is deliberately absent from this list.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd

CATEGORY_LEVELS: tuple[str, ...] = ("theory", "programming", "mathematical")

TARGET = "final_exam_score"
PASS_LABEL = "passed"
GROUP_COLUMN = "student_id"


@dataclass(frozen=True)
class FeatureSpec:
    name: str
    label: str
    unit: str
    kind: str  # "numeric" | "categorical"
    min_value: float | None
    max_value: float | None
    soft_max: float | None  # plausible upper bound; larger valid values are capped as outliers
    required: bool  # needed for a reliable prediction (missing values lower reliability)
    actionable: bool  # can the student still change it before the exam?
    description: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


FEATURE_SPECS: tuple[FeatureSpec, ...] = (
    FeatureSpec(
        "internal_pct", "Internal marks", "%", "numeric", 0, 100, None, True, True,
        "Marks from unit tests, quizzes and mid-semester exams as a percentage of the maximum.",
    ),
    FeatureSpec(
        "internal_trend", "Internal marks trend", "pts", "numeric", -100, 100, None, False, False,
        "Latest internal assessment percentage minus the earliest one (needs two or more assessments).",
    ),
    FeatureSpec(
        "attendance_pct", "Attendance", "%", "numeric", 0, 100, None, True, True,
        "Lectures attended as a percentage of lectures held so far.",
    ),
    FeatureSpec(
        "assignment_completion_pct", "Assignment completion", "%", "numeric", 0, 100, None, True, True,
        "Completed assignments as a percentage of assignments given so far.",
    ),
    FeatureSpec(
        "study_hours_per_week", "Study hours", "h/week", "numeric", 0, 60, 25, True, True,
        "Self-study hours per week for this subject (from the study log when available).",
    ),
    FeatureSpec(
        "previous_sem_pct", "Previous semester", "%", "numeric", 0, 100, None, True, False,
        "Overall percentage in the previous semester.",
    ),
    FeatureSpec(
        "prerequisite_pct", "Prerequisite subject", "%", "numeric", 0, 100, None, False, False,
        "Exam percentage in the prerequisite subject, when the subject has one.",
    ),
    FeatureSpec(
        "lab_pct", "Practical / lab", "%", "numeric", 0, 100, None, False, True,
        "Practical or lab marks as a percentage, for subjects that have a lab component.",
    ),
    FeatureSpec(
        "subject_category", "Subject type", "", "categorical", None, None, None, True, False,
        "Theory, programming or mathematical subject.",
    ),
)

SPEC_BY_NAME: dict[str, FeatureSpec] = {spec.name: spec for spec in FEATURE_SPECS}
FEATURE_NAMES: list[str] = [spec.name for spec in FEATURE_SPECS]
NUMERIC_FEATURES: list[str] = [s.name for s in FEATURE_SPECS if s.kind == "numeric"]
CATEGORICAL_FEATURES: list[str] = [s.name for s in FEATURE_SPECS if s.kind == "categorical"]
REQUIRED_FEATURES: list[str] = [s.name for s in FEATURE_SPECS if s.required]
ACTIONABLE_FEATURES: list[str] = [s.name for s in FEATURE_SPECS if s.actionable]


def normalize_category(value: Any) -> str | None:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    text = str(value).strip().lower()
    return text if text in CATEGORY_LEVELS else None


def make_feature_frame(rows: Iterable[Mapping[str, Any]]) -> pd.DataFrame:
    """Build a model-ready DataFrame (correct column order and dtypes) from feature dicts.

    Missing keys and ``None`` become NaN; the model pipeline imputes them.
    """
    records = []
    for row in rows:
        record: dict[str, Any] = {}
        for name in NUMERIC_FEATURES:
            value = row.get(name)
            record[name] = np.nan if value is None else float(value)
        record["subject_category"] = normalize_category(row.get("subject_category"))
        records.append(record)
    frame = pd.DataFrame.from_records(records, columns=FEATURE_NAMES)
    frame[NUMERIC_FEATURES] = frame[NUMERIC_FEATURES].astype("float64")
    frame["subject_category"] = frame["subject_category"].astype(object)
    return frame


def completeness(row: Mapping[str, Any]) -> float:
    """Share of required features that are present for one feature row (0..1)."""
    present = 0
    for name in REQUIRED_FEATURES:
        value = row.get(name)
        if value is None or (isinstance(value, float) and np.isnan(value)):
            continue
        present += 1
    return present / len(REQUIRED_FEATURES)


def validate_feature_row(row: Mapping[str, Any]) -> list[str]:
    """Return human-readable domain errors for one inference-time feature row."""
    errors: list[str] = []
    for spec in FEATURE_SPECS:
        value = row.get(spec.name)
        if value is None:
            continue
        if spec.kind == "categorical":
            if normalize_category(value) is None:
                errors.append(f"{spec.label}: must be one of {', '.join(CATEGORY_LEVELS)}")
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            errors.append(f"{spec.label}: must be a number")
            continue
        if np.isnan(number):
            continue
        if spec.min_value is not None and number < spec.min_value:
            errors.append(f"{spec.label}: must be at least {spec.min_value:g}")
        if spec.max_value is not None and number > spec.max_value:
            errors.append(f"{spec.label}: must be at most {spec.max_value:g}")
    return errors
