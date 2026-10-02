"""End-to-end training pipeline.

    DATA COLLECTION -> CLEANING -> VALIDATION -> FEATURES -> GROUPED SPLIT -> MODEL SELECTION (CV)
    -> TUNING -> CALIBRATION -> CONFORMAL INTERVALS -> TEST EVALUATION -> EXPLANATIONS -> ARTIFACT

Usage::

    python -m kairos_ml.training.train                 # uses / generates the synthetic dataset
    python -m kairos_ml.training.train --data path.csv # train on an institutional export
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import platform
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.frozen import FrozenEstimator
from sklearn.metrics import brier_score_loss, log_loss
from sklearn.model_selection import (
    GroupKFold,
    GroupShuffleSplit,
    RandomizedSearchCV,
    cross_val_predict,
    cross_validate,
)

from kairos_ml import __version__ as package_version
from kairos_ml.config import (
    DATASET_VERSION,
    DEFAULT_DATASET_FILE,
    INTERVAL_COVERAGE,
    MODELS_DIR,
    PASS_MARK,
    RANDOM_SEED,
)
from kairos_ml.datasets import synthetic
from kairos_ml.evaluation import metrics as M
from kairos_ml.evaluation.report import write_report
from kairos_ml.features import (
    ACTIONABLE_FEATURES,
    CATEGORY_LEVELS,
    FEATURE_NAMES,
    FEATURE_SPECS,
    GROUP_COLUMN,
    NUMERIC_FEATURES,
    PASS_LABEL,
    TARGET,
)
from kairos_ml.inference.bundle import KairosModelBundle
from kairos_ml.preprocessing.cleaning import clean
from kairos_ml.preprocessing.pipeline import make_pipeline
from kairos_ml.preprocessing.validation import validate_clean, validate_raw
from kairos_ml.training.candidates import CLASSIFICATION_CANDIDATES, REGRESSION_CANDIDATES, Candidate

log = logging.getLogger("kairos_ml.train")

CV_FOLDS = 5
SHAP_BACKGROUND_ROWS = 100
SHAP_IMPORTANCE_ROWS = 200


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def grouped_split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """70/15/15 split by student, so no student appears in more than one partition."""
    outer = GroupShuffleSplit(n_splits=1, test_size=0.30, random_state=RANDOM_SEED)
    train_idx, rest_idx = next(outer.split(df, groups=df[GROUP_COLUMN]))
    rest = df.iloc[rest_idx]
    inner = GroupShuffleSplit(n_splits=1, test_size=0.50, random_state=RANDOM_SEED)
    val_idx, test_idx = next(inner.split(rest, groups=rest[GROUP_COLUMN]))
    train, val, test = df.iloc[train_idx], rest.iloc[val_idx], rest.iloc[test_idx]
    groups = [set(part[GROUP_COLUMN]) for part in (train, val, test)]
    assert not (groups[0] & groups[1] or groups[0] & groups[2] or groups[1] & groups[2]), "group leakage"
    return train.reset_index(drop=True), val.reset_index(drop=True), test.reset_index(drop=True)


def _cv_evaluate(candidates: list[Candidate], X, y, groups, scoring: dict[str, str], primary: str) -> list[dict]:
    cv = GroupKFold(n_splits=CV_FOLDS)
    results = []
    for candidate in candidates:
        started = time.perf_counter()
        scores = cross_validate(
            make_pipeline(candidate.factory(), candidate.scale), X, y, groups=groups, cv=cv, scoring=scoring
        )
        row: dict[str, Any] = {"name": candidate.name, "baseline": candidate.baseline}
        for key in scoring:
            values = scores[f"test_{key}"]
            sign = -1 if scoring[key].startswith("neg_") else 1
            row[key] = float(sign * values.mean())
            row[f"{key}_std"] = float(values.std())
        row["seconds"] = round(time.perf_counter() - started, 2)
        results.append(row)
        log.info("  %-24s %s=%.4f", candidate.name, primary, row[primary])
    return results


def _tune(candidate: Candidate, X, y, groups, scoring: str, n_iter: int) -> tuple[dict, float] | None:
    if not candidate.search_space or n_iter <= 0:
        return None
    search = RandomizedSearchCV(
        make_pipeline(candidate.factory(), candidate.scale),
        candidate.search_space,
        n_iter=n_iter,
        scoring=scoring,
        cv=GroupKFold(n_splits=CV_FOLDS),
        random_state=RANDOM_SEED,
        n_jobs=-1,
    )
    search.fit(X, y, groups=groups)
    params = {k.removeprefix("model__"): (v.item() if hasattr(v, "item") else v) for k, v in search.best_params_.items()}
    sign = -1 if scoring.startswith("neg_") else 1
    return params, float(sign * search.best_score_)


def _build_estimator(candidate: Candidate, params: dict | None):
    pipeline = make_pipeline(candidate.factory(), candidate.scale)
    if params:
        pipeline.set_params(**{f"model__{k}": v for k, v in params.items()})
    return pipeline


def _partial_dependence(regressor, X: pd.DataFrame, feature: str, grid: np.ndarray) -> list[dict]:
    curve = []
    for value in grid:
        modified = X.copy()
        modified[feature] = float(value)
        curve.append({"value": float(value), "predicted": float(np.clip(regressor.predict(modified), 0, 100).mean())})
    return curve


def train(
    data_path: Path,
    version: str,
    output_root: Path = MODELS_DIR,
    tune_iterations: int = 15,
) -> Path:
    t_start = time.perf_counter()
    if not data_path.exists():
        log.info("Dataset %s not found; generating the synthetic dataset", data_path)
        synthetic.main(["--out", str(data_path)])

    # 1-3. collection, cleaning, validation -------------------------------------------------
    raw = pd.read_csv(data_path)
    raw_report = validate_raw(raw)
    clean_df, cleaning_log = clean(raw)
    clean_report = validate_clean(clean_df)
    log.info("Cleaned %d -> %d rows", cleaning_log.rows_in, cleaning_log.rows_out)

    # 4-5. features and grouped split --------------------------------------------------------
    train_df, val_df, test_df = grouped_split(clean_df)
    X_train, y_train, c_train, g_train = (
        train_df[FEATURE_NAMES], train_df[TARGET], train_df[PASS_LABEL], train_df[GROUP_COLUMN]
    )
    X_val, y_val, c_val = val_df[FEATURE_NAMES], val_df[TARGET], val_df[PASS_LABEL]
    X_test, y_test, c_test = test_df[FEATURE_NAMES], test_df[TARGET], test_df[PASS_LABEL]
    log.info("Split: train=%d val=%d test=%d rows", len(train_df), len(val_df), len(test_df))

    # 6. regression model selection ----------------------------------------------------------
    log.info("Regression candidates (%d-fold GroupKFold):", CV_FOLDS)
    reg_cv = _cv_evaluate(
        REGRESSION_CANDIDATES, X_train, y_train, g_train,
        {"rmse": "neg_root_mean_squared_error", "mae": "neg_mean_absolute_error", "r2": "r2"}, "rmse",
    )
    best_reg_row = min((r for r in reg_cv if not r["baseline"]), key=lambda r: r["rmse"])
    reg_candidate = next(c for c in REGRESSION_CANDIDATES if c.name == best_reg_row["name"])
    reg_tuning = _tune(reg_candidate, X_train, y_train, g_train, "neg_root_mean_squared_error", tune_iterations)
    reg_params = None
    if reg_tuning and reg_tuning[1] < best_reg_row["rmse"]:
        reg_params = reg_tuning[0]
    regressor = _build_estimator(reg_candidate, reg_params).fit(X_train, y_train)
    log.info("Selected regressor: %s (tuned=%s)", reg_candidate.name, bool(reg_params))
    # Out-of-fold residuals (grouped by student) describe the regressor's error distribution.
    oof = cross_val_predict(_build_estimator(reg_candidate, reg_params), X_train, y_train, groups=g_train,
                            cv=GroupKFold(n_splits=CV_FOLDS))
    residual_quantiles = np.quantile(y_train.to_numpy() - np.clip(oof, 0, 100), np.linspace(0, 1, 1001))

    # 7. classification model selection ------------------------------------------------------
    log.info("Classification candidates:")
    clf_cv = _cv_evaluate(
        CLASSIFICATION_CANDIDATES, X_train, c_train, g_train,
        {"log_loss": "neg_log_loss", "roc_auc": "roc_auc", "brier": "neg_brier_score",
         "balanced_accuracy": "balanced_accuracy"}, "log_loss",
    )
    best_clf_row = min((r for r in clf_cv if not r["baseline"]), key=lambda r: r["log_loss"])
    clf_candidate = next(c for c in CLASSIFICATION_CANDIDATES if c.name == best_clf_row["name"])
    clf_tuning = _tune(clf_candidate, X_train, c_train, g_train, "neg_log_loss", tune_iterations)
    clf_params = None
    if clf_tuning and clf_tuning[1] < best_clf_row["log_loss"]:
        clf_params = clf_tuning[0]
    base_classifier = _build_estimator(clf_candidate, clf_params).fit(X_train, c_train)
    log.info("Selected classifier: %s (tuned=%s)", clf_candidate.name, bool(clf_params))

    # 8. probability calibration on the validation set ---------------------------------------
    # Choose sigmoid vs isotonic by Brier score on a held-out half of validation, then refit
    # the chosen method on the full validation set. The test set is never touched.
    half = GroupShuffleSplit(n_splits=1, test_size=0.5, random_state=RANDOM_SEED)
    a_idx, b_idx = next(half.split(X_val, groups=val_df[GROUP_COLUMN]))
    calibration_scores = {}
    for method in ("sigmoid", "isotonic"):
        calibrated = CalibratedClassifierCV(FrozenEstimator(base_classifier), method=method)
        calibrated.fit(X_val.iloc[a_idx], c_val.iloc[a_idx])
        calibration_scores[method] = float(
            brier_score_loss(c_val.iloc[b_idx], calibrated.predict_proba(X_val.iloc[b_idx])[:, 1])
        )
    calibration_method = min(calibration_scores, key=calibration_scores.get)
    classifier = CalibratedClassifierCV(FrozenEstimator(base_classifier), method=calibration_method)
    classifier.fit(X_val, c_val)

    # 8b. pass-probability ensemble: classifier vs probability implied by the regressor's errors.
    # The blend weight is chosen by log loss on the validation set (w = 1 means classifier only).
    p_val_clf = classifier.predict_proba(X_val)[:, 1]
    p_val_reg = M.regression_pass_probability(regressor.predict(X_val), residual_quantiles, PASS_MARK)
    blend_scores = {
        round(w, 2): float(log_loss(c_val, w * p_val_clf + (1 - w) * p_val_reg, labels=[0, 1]))
        for w in np.linspace(0, 1, 11)
    }
    blend_weight = min(blend_scores, key=blend_scores.get)
    p_val = blend_weight * p_val_clf + (1 - blend_weight) * p_val_reg
    pass_threshold = M.best_fail_f1_threshold(c_val, p_val)

    # 9. split-conformal interval -----------------------------------------------------------
    val_pred = np.clip(regressor.predict(X_val), 0, 100)
    halfwidth = M.conformal_halfwidth(np.abs(y_val - val_pred), INTERVAL_COVERAGE)

    # 10. held-out test evaluation ----------------------------------------------------------
    test_pred = regressor.predict(X_test)
    p_test_clf = classifier.predict_proba(X_test)[:, 1]
    p_test_reg = M.regression_pass_probability(test_pred, residual_quantiles, PASS_MARK)
    p_test = blend_weight * p_test_clf + (1 - blend_weight) * p_test_reg
    baseline_pred = np.full(len(y_test), y_train.mean())
    test_regression = M.regression_metrics(y_test, test_pred)
    by_category = {}
    for level in CATEGORY_LEVELS:
        mask = (X_test["subject_category"] == level).to_numpy()
        if mask.any():
            by_category[level] = {**M.regression_metrics(y_test[mask], test_pred[mask]), "n": int(mask.sum())}
    test_classification = M.classification_metrics(c_test, p_test, pass_threshold)
    test_classification_uncalibrated_brier = float(
        brier_score_loss(c_test, base_classifier.predict_proba(X_test)[:, 1])
    )
    agreement = float(np.mean((np.clip(test_pred, 0, 100) >= PASS_MARK) == (p_test >= pass_threshold)))

    # 11. explanations: background + global importance --------------------------------------
    background = X_train.sample(n=min(SHAP_BACKGROUND_ROWS, len(X_train)), random_state=RANDOM_SEED)
    reference = {
        name: {str(q): float(X_train[name].quantile(q / 100)) for q in (5, 10, 25, 50, 75, 90, 95)}
        for name in NUMERIC_FEATURES
    }
    bundle = KairosModelBundle(
        version=version,
        regressor=regressor,
        classifier=classifier,
        pass_mark=PASS_MARK,
        pass_threshold=pass_threshold,
        interval_halfwidth=halfwidth,
        interval_coverage=INTERVAL_COVERAGE,
        background=background,
        metadata={},
        residual_quantiles=residual_quantiles,
        blend_weight=blend_weight,
    )
    sample = X_test.sample(n=min(SHAP_IMPORTANCE_ROWS, len(X_test)), random_state=RANDOM_SEED)
    t_shap = time.perf_counter()
    explanations = bundle.explain(sample)
    shap_seconds_per_row = (time.perf_counter() - t_shap) / len(sample)
    shap_matrix = np.array([[e.contributions[f] for f in FEATURE_NAMES] for e in explanations])
    additivity_error = float(max(
        abs(e.raw_prediction - p) for e, p in zip(explanations, regressor.predict(sample))
    ))
    importance = []
    for j, name in enumerate(FEATURE_NAMES):
        entry = {"feature": name, "mean_abs_contribution": float(np.abs(shap_matrix[:, j]).mean())}
        if name in NUMERIC_FEATURES:
            values = sample[name].to_numpy(dtype=float)
            mask = ~np.isnan(values)
            if mask.sum() > 2 and np.std(values[mask]) > 0:
                entry["direction"] = float(np.corrcoef(values[mask], shap_matrix[mask, j])[0, 1])
        importance.append(entry)
    importance.sort(key=lambda e: e["mean_abs_contribution"], reverse=True)

    pd_sample = X_train.sample(n=min(500, len(X_train)), random_state=RANDOM_SEED)
    grids = {
        "attendance_pct": np.arange(40, 101, 5),
        "study_hours_per_week": np.array([0, 0.5, 1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12, 15]),
        "assignment_completion_pct": np.arange(0, 101, 10),
        "internal_pct": np.arange(20, 101, 5),
    }
    partial_dependence = {f: _partial_dependence(regressor, pd_sample, f, g) for f, g in grids.items()}

    # 12. serialisation ---------------------------------------------------------------------
    trained_at = datetime.now(timezone.utc).replace(microsecond=0)
    metadata: dict[str, Any] = {
        "version": version,
        "trained_at": trained_at.isoformat(),
        "package_version": package_version,
        "dataset": {
            "version": DATASET_VERSION if data_path == DEFAULT_DATASET_FILE else data_path.stem,
            "path": data_path.name,
            "sha256": _sha256(data_path),
            "synthetic": data_path == DEFAULT_DATASET_FILE or "synthetic" in data_path.name,
            "rows_raw": cleaning_log.rows_in,
            "rows_clean": cleaning_log.rows_out,
            "students": int(clean_df[GROUP_COLUMN].nunique()),
            "split": {"train": len(train_df), "validation": len(val_df), "test": len(test_df)},
            "split_strategy": "GroupShuffleSplit by student_id (70/15/15)",
            "target_mean": float(clean_df[TARGET].mean()),
            "fail_rate": float(1 - clean_df[PASS_LABEL].mean()),
        },
        "pass_mark": PASS_MARK,
        "features": [spec.to_dict() for spec in FEATURE_SPECS],
        "actionable_features": ACTIONABLE_FEATURES,
        "regression": {
            "selected": reg_candidate.name,
            "tuned_params": reg_params,
            "tuning": {"best_cv_rmse": reg_tuning[1]} if reg_tuning else None,
            "cv_results": reg_cv,
            "test": test_regression,
            "test_baseline_mean": M.regression_metrics(y_test, baseline_pred),
            "test_by_category": by_category,
        },
        "classification": {
            "selected": clf_candidate.name,
            "tuned_params": clf_params,
            "tuning": {"best_cv_log_loss": clf_tuning[1]} if clf_tuning else None,
            "selection_metric": "cross-validated log loss",
            "cv_results": clf_cv,
            "calibration_method": calibration_method,
            "calibration_selection_brier": calibration_scores,
            "test": test_classification,
            "test_brier_uncalibrated": test_classification_uncalibrated_brier,
            "calibration_bins": M.calibration_bins(c_test, p_test),
            "regression_classifier_agreement": agreement,
            "probability_ensemble": {
                "blend_weight_classifier": blend_weight,
                "validation_log_loss_by_weight": blend_scores,
                "test_log_loss": {
                    "classifier_only": float(log_loss(c_test, p_test_clf, labels=[0, 1])),
                    "regression_implied_only": float(log_loss(c_test, p_test_reg, labels=[0, 1])),
                    "ensemble": float(log_loss(c_test, p_test, labels=[0, 1])),
                },
            },
        },
        "interval": {
            "method": "split conformal (absolute residuals on validation set)",
            "target_coverage": INTERVAL_COVERAGE,
            "halfwidth": halfwidth,
            "test_coverage": M.interval_coverage(y_test, test_pred, halfwidth),
        },
        "explainability": {
            "method": "Exact interventional Shapley values (shap.explainers.Exact) on raw features",
            "background_rows": len(background),
            "global_importance": importance,
            "additivity_max_error": additivity_error,
            "seconds_per_explanation": shap_seconds_per_row,
            "partial_dependence": partial_dependence,
        },
        "reference_distribution": reference,
        "data_quality": {
            "raw_validation": raw_report.to_dict(),
            "cleaning": cleaning_log.to_dict(),
            "clean_validation": clean_report.to_dict(),
        },
        "environment": {
            "python": platform.python_version(),
            "sklearn": sklearn.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
        },
        "training_seconds": None,
    }
    metadata["training_seconds"] = round(time.perf_counter() - t_start, 1)
    bundle.metadata = metadata

    out_dir = output_root / version
    out_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, out_dir / "model.joblib", compress=3)
    (out_dir / "metadata.json").write_text(json.dumps(metadata, indent=2, default=str), encoding="utf-8")
    write_report(out_dir / "evaluation_report.md", metadata)
    log.info("Saved model bundle to %s (%.1fs)", out_dir, metadata["training_seconds"])
    return out_dir


def main(argv: list[str] | None = None) -> Path:
    parser = argparse.ArgumentParser(description="Train the Kairos prediction models.")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATASET_FILE)
    parser.add_argument("--version", default=f"kairos-v{datetime.now():%Y.%m.%d}")
    parser.add_argument("--output-root", type=Path, default=MODELS_DIR)
    parser.add_argument("--tune-iterations", type=int, default=15)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    return train(args.data, args.version, args.output_root, args.tune_iterations)


if __name__ == "__main__":
    main()
