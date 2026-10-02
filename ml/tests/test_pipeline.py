import numpy as np
import pandas as pd
import pytest

from kairos_ml.config import PASS_MARK
from kairos_ml.datasets.synthetic import generate
from kairos_ml.features import (
    FEATURE_NAMES,
    GROUP_COLUMN,
    PASS_LABEL,
    TARGET,
    completeness,
    make_feature_frame,
    validate_feature_row,
)
from kairos_ml.preprocessing.cleaning import clean
from kairos_ml.preprocessing.validation import DataValidationError, validate_clean, validate_raw
from kairos_ml.training.train import grouped_split


@pytest.fixture(scope="module")
def raw() -> pd.DataFrame:
    return generate(n_students=300, seed=7)


def test_generator_is_reproducible():
    a = generate(n_students=50, seed=11)
    b = generate(n_students=50, seed=11)
    pd.testing.assert_frame_equal(a, b)


def test_generator_distribution_is_plausible(raw):
    scores = raw[TARGET].dropna()
    assert 45 < scores.mean() < 65
    assert 0.05 < (scores < PASS_MARK).mean() < 0.25


def test_target_is_not_a_feature():
    assert TARGET not in FEATURE_NAMES
    assert PASS_LABEL not in FEATURE_NAMES


def test_raw_validation_reports_injected_defects(raw):
    report = validate_raw(raw)
    checks = {(i.column, i.check) for i in report.issues}
    assert ("*", "duplicates") in checks
    assert ("attendance_pct", "domain") in checks
    assert ("subject_category", "labels") in checks


def test_cleaning_fixes_defects(raw):
    cleaned, log = clean(raw)
    assert log.duplicates_removed > 0
    assert cleaned[TARGET].notna().all()
    assert cleaned["attendance_pct"].dropna().between(0, 100).all()
    assert cleaned["study_hours_per_week"].dropna().between(0, 25).all()
    assert set(cleaned["subject_category"]) <= {"theory", "programming", "mathematical"}
    assert ((cleaned[TARGET] >= PASS_MARK).astype(int) == cleaned[PASS_LABEL]).all()
    validate_clean(cleaned)  # must not raise


def test_clean_validation_rejects_bad_data(raw):
    cleaned, _ = clean(raw)
    broken = cleaned.copy()
    broken.loc[0, "attendance_pct"] = 140
    with pytest.raises(DataValidationError):
        validate_clean(broken)


def test_grouped_split_has_no_student_overlap(raw):
    cleaned, _ = clean(raw)
    train, val, test = grouped_split(cleaned)
    assert not set(train[GROUP_COLUMN]) & set(test[GROUP_COLUMN])
    assert not set(train[GROUP_COLUMN]) & set(val[GROUP_COLUMN])
    assert len(train) + len(val) + len(test) == len(cleaned)


def test_feature_row_validation():
    assert validate_feature_row({"attendance_pct": 120}) == ["Attendance: must be at most 100"]
    assert validate_feature_row({"subject_category": "history"})
    assert validate_feature_row({"internal_pct": 70, "subject_category": "Theory"}) == []


def test_make_feature_frame_handles_missing_values():
    frame = make_feature_frame([{"internal_pct": 70, "subject_category": "theory"}])
    assert list(frame.columns) == FEATURE_NAMES
    assert np.isnan(frame.loc[0, "lab_pct"])
    assert completeness({"internal_pct": 70, "subject_category": "theory"}) == pytest.approx(2 / 6)
