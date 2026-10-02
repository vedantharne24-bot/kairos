"""Deterministic cleaning of raw academic exports.

Policy (documented in ML_DOCUMENTATION.md):
* Category labels are normalised (trim + lowercase); unknown categories drop the row.
* Exact duplicate records are removed.
* Physically impossible values (outside the feature's domain) are set to missing rather than
  clipped, because the intended value is unknown (105 % could be 100 % or 10.5 %).
* Valid but implausible values above a feature's ``soft_max`` are capped (winsorised).
* Rows with a missing target are dropped (a student who was absent has no label).
* The pass label is recomputed from the target so the two can never disagree.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from kairos_ml.config import PASS_MARK
from kairos_ml.features import FEATURE_SPECS, NUMERIC_FEATURES, PASS_LABEL, TARGET, normalize_category


@dataclass
class CleaningLog:
    rows_in: int = 0
    rows_out: int = 0
    duplicates_removed: int = 0
    unknown_category_rows_dropped: int = 0
    missing_target_rows_dropped: int = 0
    categories_normalized: int = 0
    domain_violations_set_missing: dict[str, int] = field(default_factory=dict)
    outliers_capped: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, CleaningLog]:
    log = CleaningLog(rows_in=len(raw))
    df = raw.copy()

    for column in NUMERIC_FEATURES + [TARGET]:
        df[column] = pd.to_numeric(df[column], errors="coerce").astype("float64")

    original = df["subject_category"].astype(object)
    normalized = original.map(normalize_category)
    log.categories_normalized = int(((original != normalized) & normalized.notna()).sum())
    df["subject_category"] = normalized
    unknown = df["subject_category"].isna()
    log.unknown_category_rows_dropped = int(unknown.sum())
    df = df[~unknown]

    content_columns = [c for c in df.columns if c not in ("record_id", PASS_LABEL)]
    duplicated = df.duplicated(subset=content_columns)
    log.duplicates_removed = int(duplicated.sum())
    df = df[~duplicated]

    for spec in FEATURE_SPECS:
        if spec.kind != "numeric":
            continue
        column = df[spec.name]
        invalid = (column < spec.min_value) | (column > spec.max_value)
        if invalid.any():
            log.domain_violations_set_missing[spec.name] = int(invalid.sum())
            df.loc[invalid, spec.name] = np.nan
        if spec.soft_max is not None:
            over = df[spec.name] > spec.soft_max
            if over.any():
                log.outliers_capped[spec.name] = int(over.sum())
                df.loc[over, spec.name] = spec.soft_max

    target_bad = df[TARGET].isna() | (df[TARGET] < 0) | (df[TARGET] > 100)
    log.missing_target_rows_dropped = int(target_bad.sum())
    df = df[~target_bad].copy()
    df[PASS_LABEL] = (df[TARGET] >= PASS_MARK).astype(int)

    df = df.reset_index(drop=True)
    log.rows_out = len(df)
    return df, log
