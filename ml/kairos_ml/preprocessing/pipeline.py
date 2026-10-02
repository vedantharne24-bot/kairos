"""Feature preprocessing shared by all candidate models.

Imputation and encoding are fitted inside each model's pipeline, so cross-validation never
leaks statistics from validation folds into training folds.
"""

from __future__ import annotations

from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from kairos_ml.features import CATEGORICAL_FEATURES, CATEGORY_LEVELS, NUMERIC_FEATURES


def build_preprocessor(scale: bool) -> ColumnTransformer:
    """Median imputation with missing-value indicators (+ scaling for linear models)."""
    numeric_steps: list = [("impute", SimpleImputer(strategy="median", add_indicator=True))]
    if scale:
        numeric_steps.append(("scale", StandardScaler()))
    categorical = OneHotEncoder(
        categories=[list(CATEGORY_LEVELS)], handle_unknown="ignore", sparse_output=False
    )
    return ColumnTransformer(
        [
            ("numeric", Pipeline(numeric_steps), NUMERIC_FEATURES),
            ("category", categorical, CATEGORICAL_FEATURES),
        ],
        verbose_feature_names_out=False,
    )


def make_pipeline(estimator, scale: bool) -> Pipeline:
    return Pipeline([("preprocess", build_preprocessor(scale)), ("model", estimator)])
