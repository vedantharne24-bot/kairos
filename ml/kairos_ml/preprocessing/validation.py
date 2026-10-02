"""Dataset validation: schema, domain, missingness and label checks.

``validate_raw`` describes problems in an incoming export (informational).
``validate_clean`` is a hard gate before training: any error raises ``DataValidationError``.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import pandas as pd

from kairos_ml.config import PASS_MARK
from kairos_ml.features import (
    CATEGORY_LEVELS,
    FEATURE_SPECS,
    GROUP_COLUMN,
    NUMERIC_FEATURES,
    PASS_LABEL,
    REQUIRED_FEATURES,
    TARGET,
)

REQUIRED_COLUMNS = [GROUP_COLUMN, *[s.name for s in FEATURE_SPECS], TARGET]

# Maximum tolerated share of missing values per required feature after cleaning.
MAX_MISSING_RATE_REQUIRED = 0.10
MIN_ROWS = 500
MIN_MINORITY_CLASS_RATE = 0.03


class DataValidationError(ValueError):
    def __init__(self, report: "ValidationReport"):
        super().__init__("; ".join(f"{i.column}: {i.detail}" for i in report.errors))
        self.report = report


@dataclass
class ValidationIssue:
    column: str
    check: str
    severity: str  # "error" | "warning"
    count: int
    detail: str


@dataclass
class ValidationReport:
    stage: str
    n_rows: int
    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def passed(self) -> bool:
        return not self.errors

    def add(self, column: str, check: str, severity: str, count: int, detail: str) -> None:
        self.issues.append(ValidationIssue(column, check, severity, int(count), detail))

    def to_dict(self) -> dict[str, Any]:
        return {"stage": self.stage, "n_rows": self.n_rows, "passed": self.passed,
                "issues": [asdict(i) for i in self.issues]}


def _domain_violations(df: pd.DataFrame, report: ValidationReport, severity: str) -> None:
    for spec in FEATURE_SPECS:
        if spec.kind != "numeric" or spec.name not in df:
            continue
        values = pd.to_numeric(df[spec.name], errors="coerce")
        bad = ((values < spec.min_value) | (values > spec.max_value)).sum()
        if bad:
            report.add(spec.name, "domain", severity, bad,
                       f"{bad} values outside [{spec.min_value:g}, {spec.max_value:g}]")


def validate_raw(df: pd.DataFrame) -> ValidationReport:
    report = ValidationReport(stage="raw", n_rows=len(df))
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    for column in missing_cols:
        report.add(column, "schema", "error", 0, "required column is missing")
    if missing_cols:
        return report

    _domain_violations(df, report, "warning")
    categories = df["subject_category"].dropna().astype(str)
    nonstandard = (~categories.isin(CATEGORY_LEVELS)).sum()
    if nonstandard:
        report.add("subject_category", "labels", "warning", nonstandard, f"{nonstandard} non-standard labels")
    duplicates = df.drop(columns=["record_id"], errors="ignore").duplicated().sum()
    if duplicates:
        report.add("*", "duplicates", "warning", duplicates, f"{duplicates} duplicate rows")
    for column in NUMERIC_FEATURES + [TARGET]:
        missing = df[column].isna().sum()
        if missing:
            report.add(column, "missing", "warning", missing, f"{missing / len(df):.1%} missing")
    return report


def validate_clean(df: pd.DataFrame) -> ValidationReport:
    report = ValidationReport(stage="clean", n_rows=len(df))
    for column in REQUIRED_COLUMNS:
        if column not in df.columns:
            report.add(column, "schema", "error", 0, "required column is missing")
    if report.errors:
        raise DataValidationError(report)

    if len(df) < MIN_ROWS:
        report.add("*", "size", "error", len(df), f"only {len(df)} rows; need at least {MIN_ROWS}")
    _domain_violations(df, report, "error")

    bad_categories = (~df["subject_category"].isin(CATEGORY_LEVELS)).sum()
    if bad_categories:
        report.add("subject_category", "labels", "error", bad_categories, "unknown category after cleaning")

    if df[TARGET].isna().any():
        report.add(TARGET, "missing", "error", df[TARGET].isna().sum(), "target must not be missing")
    target_out = ((df[TARGET] < 0) | (df[TARGET] > 100)).sum()
    if target_out:
        report.add(TARGET, "domain", "error", target_out, "target outside [0, 100]")

    if PASS_LABEL in df:
        inconsistent = ((df[TARGET] >= PASS_MARK).astype(int) != df[PASS_LABEL]).sum()
        if inconsistent:
            report.add(PASS_LABEL, "consistency", "error", inconsistent, "label disagrees with target")
        minority = min(df[PASS_LABEL].mean(), 1 - df[PASS_LABEL].mean())
        if minority < MIN_MINORITY_CLASS_RATE:
            report.add(PASS_LABEL, "balance", "error", 0, f"minority class only {minority:.1%}")

    for column in REQUIRED_FEATURES:
        if column == "subject_category":
            continue
        rate = df[column].isna().mean()
        if rate > MAX_MISSING_RATE_REQUIRED:
            report.add(column, "missing", "error", df[column].isna().sum(),
                       f"{rate:.1%} missing exceeds {MAX_MISSING_RATE_REQUIRED:.0%}")
        elif rate > 0:
            report.add(column, "missing", "warning", df[column].isna().sum(), f"{rate:.1%} missing (imputed)")

    if df.duplicated().any():
        report.add("*", "duplicates", "error", df.duplicated().sum(), "duplicates remain after cleaning")

    if not report.passed:
        raise DataValidationError(report)
    return report
