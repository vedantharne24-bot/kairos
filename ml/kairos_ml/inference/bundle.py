"""The serialised model bundle used for serving.

A bundle packages everything inference needs, so the backend never re-implements model logic:

* ``regressor``   - sklearn Pipeline predicting the final exam score (0-100)
* ``classifier``  - calibrated classifier giving P(pass)
* ``interval_halfwidth`` - split-conformal half-width for the "likely range"
* ``residual_quantiles`` / ``blend_weight`` - the final P(pass) blends the classifier with the
  probability implied by the regressor's out-of-fold error distribution (weight chosen on validation)
* ``background``  - reference rows for SHAP explanations
* ``metadata``    - version, metrics, feature contract, reference percentiles

Explanations are exact interventional Shapley values (``shap.explainers.Exact``) computed on
the raw, human-meaningful features, so each contribution maps to one input the student
recognises and ``base_value + sum(contributions) == raw regressor output``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from kairos_ml.evaluation.metrics import regression_pass_probability
from kairos_ml.features import CATEGORY_LEVELS, FEATURE_NAMES, NUMERIC_FEATURES, make_feature_frame

_CATEGORY_CODES = {name: float(i) for i, name in enumerate(CATEGORY_LEVELS)}
_CATEGORY_ARRAY = np.array(CATEGORY_LEVELS, dtype=object)


@dataclass
class Explanation:
    base_value: float
    raw_prediction: float
    contributions: dict[str, float]


class KairosModelBundle:
    def __init__(
        self,
        *,
        version: str,
        regressor: Any,
        classifier: Any,
        pass_mark: float,
        pass_threshold: float,
        interval_halfwidth: float,
        interval_coverage: float,
        background: pd.DataFrame,
        metadata: dict[str, Any],
        residual_quantiles: np.ndarray | None = None,
        blend_weight: float = 1.0,
    ) -> None:
        self.version = version
        self.regressor = regressor
        self.classifier = classifier
        self.pass_mark = pass_mark
        self.pass_threshold = pass_threshold
        self.interval_halfwidth = interval_halfwidth
        self.interval_coverage = interval_coverage
        self.background = background[FEATURE_NAMES].reset_index(drop=True)
        self.metadata = metadata
        self.residual_quantiles = residual_quantiles
        self.blend_weight = blend_weight
        self._explainer = None

    # Explainers hold closures and are rebuilt lazily after loading.
    def __getstate__(self) -> dict[str, Any]:
        state = self.__dict__.copy()
        state["_explainer"] = None
        return state

    @staticmethod
    def _as_frame(X: pd.DataFrame | list[dict]) -> pd.DataFrame:
        if isinstance(X, pd.DataFrame):
            return make_feature_frame(X.to_dict(orient="records"))
        return make_feature_frame(X)

    def predict(self, X: pd.DataFrame | list[dict]) -> pd.DataFrame:
        frame = self._as_frame(X)
        raw = np.asarray(self.regressor.predict(frame), dtype=float)
        score = np.clip(raw, 0, 100)
        classifier_probability = np.asarray(self.classifier.predict_proba(frame)[:, 1], dtype=float)
        if self.residual_quantiles is not None and self.blend_weight < 1.0:
            implied = regression_pass_probability(score, self.residual_quantiles, self.pass_mark)
            pass_probability = self.blend_weight * classifier_probability + (1 - self.blend_weight) * implied
        else:
            pass_probability = classifier_probability
        return pd.DataFrame(
            {
                "predicted_score": score,
                "raw_score": raw,
                "interval_low": np.clip(score - self.interval_halfwidth, 0, 100),
                "interval_high": np.clip(score + self.interval_halfwidth, 0, 100),
                "pass_probability": pass_probability,
                "likely_pass": pass_probability >= self.pass_threshold,
            }
        )

    # --- explanations -------------------------------------------------------------------
    @staticmethod
    def _encode(frame: pd.DataFrame) -> np.ndarray:
        numeric = frame[NUMERIC_FEATURES].to_numpy(dtype=float)
        codes = frame["subject_category"].map(_CATEGORY_CODES).astype(float).to_numpy()
        return np.column_stack([numeric, codes])

    @staticmethod
    def _decode(encoded: np.ndarray) -> pd.DataFrame:
        frame = pd.DataFrame(encoded[:, : len(NUMERIC_FEATURES)], columns=NUMERIC_FEATURES)
        frame["subject_category"] = _CATEGORY_ARRAY[encoded[:, -1].astype(int)]
        return frame[FEATURE_NAMES]

    def _get_explainer(self):
        if self._explainer is None:
            import shap

            def model_fn(encoded: np.ndarray) -> np.ndarray:
                return np.asarray(self.regressor.predict(self._decode(encoded)), dtype=float)

            masker = shap.maskers.Independent(self._encode(self.background), max_samples=len(self.background))
            self._explainer = shap.explainers.Exact(model_fn, masker)
        return self._explainer

    def explain(self, X: pd.DataFrame | list[dict]) -> list[Explanation]:
        frame = self._as_frame(X)
        if frame.empty:
            return []
        result = self._get_explainer()(self._encode(frame), silent=True)
        values = np.atleast_2d(result.values)
        base_values = np.atleast_1d(result.base_values)
        explanations = []
        for row_values, base in zip(values, base_values):
            contributions = {name: float(v) for name, v in zip(FEATURE_NAMES, row_values)}
            explanations.append(
                Explanation(
                    base_value=float(base),
                    raw_prediction=float(base + row_values.sum()),
                    contributions=contributions,
                )
            )
        return explanations


def load_bundle(path: str | Path) -> KairosModelBundle:
    bundle = joblib.load(path)
    if not isinstance(bundle, KairosModelBundle):
        raise TypeError(f"{path} does not contain a KairosModelBundle")
    return bundle
