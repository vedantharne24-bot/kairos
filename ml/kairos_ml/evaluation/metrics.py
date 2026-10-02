"""Metric helpers for regression, classification, calibration and interval coverage."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)


def regression_metrics(y_true, y_pred) -> dict[str, float]:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.clip(np.asarray(y_pred, dtype=float), 0, 100)
    return {
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "r2": float(r2_score(y_true, y_pred)),
        "within_5_marks": float(np.mean(np.abs(y_true - y_pred) <= 5)),
        "within_10_marks": float(np.mean(np.abs(y_true - y_pred) <= 10)),
    }


def classification_metrics(y_pass, p_pass, threshold: float) -> dict:
    """Metrics with the *fail* class treated as the positive (intervention) class."""
    y_pass = np.asarray(y_pass, dtype=int)
    p_pass = np.asarray(p_pass, dtype=float)
    y_fail = 1 - y_pass
    predicted_fail = (p_pass < threshold).astype(int)
    p_fail = 1 - p_pass
    tn, fp, fn, tp = confusion_matrix(y_fail, predicted_fail, labels=[0, 1]).ravel()
    return {
        "threshold_pass_probability": float(threshold),
        "accuracy": float(accuracy_score(y_fail, predicted_fail)),
        "balanced_accuracy": float(balanced_accuracy_score(y_fail, predicted_fail)),
        "fail_precision": float(precision_score(y_fail, predicted_fail, zero_division=0)),
        "fail_recall": float(recall_score(y_fail, predicted_fail, zero_division=0)),
        "fail_f1": float(f1_score(y_fail, predicted_fail, zero_division=0)),
        "pass_precision": float(precision_score(y_pass, 1 - predicted_fail, zero_division=0)),
        "pass_recall": float(recall_score(y_pass, 1 - predicted_fail, zero_division=0)),
        "macro_f1": float(f1_score(y_fail, predicted_fail, average="macro", zero_division=0)),
        "roc_auc": float(roc_auc_score(y_fail, p_fail)),
        "pr_auc_fail": float(average_precision_score(y_fail, p_fail)),
        "brier": float(brier_score_loss(y_pass, p_pass)),
        "confusion_matrix": {
            "labels": ["actual fail", "actual pass"],
            "predicted_fail": [int(tp), int(fp)],
            "predicted_pass": [int(fn), int(tn)],
        },
        "fail_rate": float(y_fail.mean()),
    }


def best_fail_f1_threshold(y_pass, p_pass) -> float:
    """Pass-probability threshold below which a student is flagged, maximising fail-class F1."""
    y_fail = 1 - np.asarray(y_pass, dtype=int)
    p_pass = np.asarray(p_pass, dtype=float)
    candidates = np.round(np.arange(0.20, 0.91, 0.01), 2)
    scores = [f1_score(y_fail, (p_pass < t).astype(int), zero_division=0) for t in candidates]
    return float(candidates[int(np.argmax(scores))])


def calibration_bins(y_pass, p_pass, n_bins: int = 10) -> list[dict]:
    y_pass = np.asarray(y_pass, dtype=int)
    p_pass = np.asarray(p_pass, dtype=float)
    edges = np.linspace(0, 1, n_bins + 1)
    bins = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        mask = (p_pass >= lo) & ((p_pass < hi) | (hi == 1.0))
        if mask.sum() == 0:
            continue
        bins.append({
            "bin": f"{lo:.1f}-{hi:.1f}",
            "mean_predicted": float(p_pass[mask].mean()),
            "observed_pass_rate": float(y_pass[mask].mean()),
            "count": int(mask.sum()),
        })
    return bins


def conformal_halfwidth(abs_residuals, coverage: float) -> float:
    """Split-conformal quantile with the finite-sample correction."""
    residuals = np.sort(np.asarray(abs_residuals, dtype=float))
    n = len(residuals)
    level = min(1.0, np.ceil((n + 1) * coverage) / n)
    return float(np.quantile(residuals, level, method="higher"))


def interval_coverage(y_true, y_pred, halfwidth: float) -> float:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.clip(np.asarray(y_pred, dtype=float), 0, 100)
    low, high = np.clip(y_pred - halfwidth, 0, 100), np.clip(y_pred + halfwidth, 0, 100)
    return float(np.mean((y_true >= low) & (y_true <= high)))


def regression_pass_probability(predicted, residual_quantiles, pass_mark: float) -> np.ndarray:
    """P(actual >= pass_mark) when actual = predicted + residual, residuals ~ empirical distribution."""
    predicted = np.clip(np.asarray(predicted, dtype=float), 0, 100)
    quantiles = np.asarray(residual_quantiles, dtype=float)
    below = np.searchsorted(quantiles, pass_mark - predicted, side="left") / len(quantiles)
    return np.clip(1.0 - below, 0.001, 0.999)
