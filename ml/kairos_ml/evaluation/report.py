"""Human-readable evaluation report (Markdown) generated from training metadata."""

from __future__ import annotations

from pathlib import Path
from typing import Any

LABELS = {
    "internal_pct": "Internal marks",
    "internal_trend": "Internal marks trend",
    "attendance_pct": "Attendance",
    "assignment_completion_pct": "Assignment completion",
    "study_hours_per_week": "Study hours / week",
    "previous_sem_pct": "Previous semester",
    "prerequisite_pct": "Prerequisite subject",
    "lab_pct": "Practical / lab",
    "subject_category": "Subject type",
}


def _table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def write_report(path: Path, meta: dict[str, Any]) -> None:
    ds, reg, clf, interval, xai = (
        meta["dataset"], meta["regression"], meta["classification"], meta["interval"], meta["explainability"]
    )
    rt, rb, ct = reg["test"], reg["test_baseline_mean"], clf["test"]
    cm = ct["confusion_matrix"]
    out: list[str] = []
    out.append(f"# Model evaluation report — `{meta['version']}`\n")
    out.append(f"Trained {meta['trained_at']} in {meta['training_seconds']} s · pass mark {meta['pass_mark']:g}/100\n")
    if ds["synthetic"]:
        out.append(
            "> **Synthetic data notice.** This model was trained on a reproducible synthetic dataset "
            "built for development and demonstration. Its metrics describe how well the pipeline "
            "recovers the relationships encoded in that dataset — they are **not** evidence of accuracy "
            "on any real student population. Retrain on institutional records before real use.\n"
        )

    out.append("## 1. Data\n")
    out.append(_table(
        ["Item", "Value"],
        [
            ["Dataset", f"`{ds['path']}` ({ds['version']})"],
            ["SHA-256", f"`{ds['sha256'][:16]}…`"],
            ["Rows raw → clean", f"{ds['rows_raw']} → {ds['rows_clean']}"],
            ["Students", ds["students"]],
            ["Split", f"train {ds['split']['train']} / validation {ds['split']['validation']} / test {ds['split']['test']} rows"],
            ["Split strategy", ds["split_strategy"]],
            ["Target mean / fail rate", f"{ds['target_mean']:.1f} / {ds['fail_rate']:.1%}"],
        ],
    ))
    cleaning = meta["data_quality"]["cleaning"]
    out.append("\n**Cleaning actions:** "
               f"{cleaning['duplicates_removed']} duplicates removed; "
               f"{cleaning['categories_normalized']} category labels normalised; "
               f"{cleaning['missing_target_rows_dropped']} rows without a target dropped; "
               f"impossible values set to missing: {cleaning['domain_violations_set_missing'] or 'none'}; "
               f"outliers capped: {cleaning['outliers_capped'] or 'none'}.\n")
    out.append("Splitting is grouped by student so that no student's subjects appear in both training and "
               "evaluation data — otherwise the model could memorise a student's general ability and the "
               "test score would be optimistic (leakage). The final exam score is the target and is never "
               "used as an input.\n")

    out.append("## 2. Model selection (5-fold GroupKFold on the training set)\n")
    out.append("### Expected marks — regression\n")
    out.append(_table(
        ["Model", "RMSE", "MAE", "R²", "Fit time (s)"],
        [[("**" + r["name"] + "**") if r["name"] == reg["selected"] else r["name"] + (" (baseline)" if r["baseline"] else ""),
          f"{r['rmse']:.2f} ± {r['rmse_std']:.2f}", f"{r['mae']:.2f}", f"{r['r2']:.3f}", r["seconds"]]
         for r in reg["cv_results"]],
    ))
    out.append(f"\nSelected **{reg['selected']}** (lowest cross-validated RMSE)."
               + (f" Randomised search improved it further with {reg['tuned_params']}." if reg["tuned_params"] else
                  " Randomised search did not beat the default configuration, so defaults were kept.") + "\n")
    out.append("### Pass / fail — classification\n")
    out.append(_table(
        ["Model", "Log loss", "ROC-AUC", "Brier", "Balanced acc.", "Fit time (s)"],
        [[("**" + r["name"] + "**") if r["name"] == clf["selected"] else r["name"] + (" (baseline)" if r["baseline"] else ""),
          f"{r['log_loss']:.4f} ± {r['log_loss_std']:.4f}", f"{r['roc_auc']:.3f}", f"{r['brier']:.4f}",
          f"{r['balanced_accuracy']:.3f}", r["seconds"]]
         for r in clf["cv_results"]],
    ))
    out.append(f"\nSelected **{clf['selected']}** (lowest cross-validated log loss — a proper scoring rule: students see "
               "these probabilities, so their accuracy matters, not just their ranking). Probabilities were "
               f"calibrated with **{clf['calibration_method']}** scaling on the validation set "
               f"(chosen by Brier score: {', '.join(f'{k} {v:.4f}' for k, v in clf['calibration_selection_brier'].items())}).\n")
    ens = clf["probability_ensemble"]
    out.append("### Pass-probability ensemble\n")
    out.append(f"The final pass probability blends the calibrated classifier (weight **{ens['blend_weight_classifier']:.1f}**) "
               "with the probability implied by the expected-marks model and its out-of-fold error distribution "
               "(weight chosen by validation log loss). This keeps both outputs consistent where a single model "
               "misses non-linear effects.\n")
    out.append(_table(["Test log loss", "Value"],
                      [[k.replace("_", " "), f"{v:.4f}"] for k, v in ens["test_log_loss"].items()]))
    out.append("")

    out.append("## 3. Held-out test results\n")
    out.append("### Regression\n")
    out.append(_table(
        ["Metric", "Model", "Mean baseline", "Meaning"],
        [
            ["MAE", f"{rt['mae']:.2f}", f"{rb['mae']:.2f}", "Average absolute error in marks"],
            ["RMSE", f"{rt['rmse']:.2f}", f"{rb['rmse']:.2f}", "Penalises large misses more heavily"],
            ["R²", f"{rt['r2']:.3f}", f"{rb['r2']:.3f}", "Share of score variance explained"],
            ["Within ±5 marks", f"{rt['within_5_marks']:.1%}", f"{rb['within_5_marks']:.1%}", "Predictions close to the actual mark"],
            ["Within ±10 marks", f"{rt['within_10_marks']:.1%}", f"{rb['within_10_marks']:.1%}", ""],
        ],
    ))
    out.append(f"\nOn unseen students the model is off by **{rt['mae']:.1f} marks on average**, versus "
               f"{rb['mae']:.1f} for always predicting the class average. It explains {rt['r2']:.0%} of the variation "
               "in exam scores; the rest reflects exam-day variation and factors the inputs do not capture "
               "(by construction the synthetic data contains such unobserved factors).\n")
    out.append(_table(
        ["Subject type", "n", "MAE", "RMSE", "R²"],
        [[k, v["n"], f"{v['mae']:.2f}", f"{v['rmse']:.2f}", f"{v['r2']:.3f}"] for k, v in reg["test_by_category"].items()],
    ))
    out.append(f"\n**Likely range.** A split-conformal interval of ±{interval['halfwidth']:.1f} marks targets "
               f"{interval['target_coverage']:.0%} coverage; observed test coverage was **{interval['test_coverage']:.1%}**. "
               "This is the band students see around their predicted score.\n")

    out.append("### Classification (fail = positive class)\n")
    out.append(_table(
        ["Metric", "Value", "Meaning"],
        [
            ["Decision threshold", f"P(pass) < {ct['threshold_pass_probability']:.2f}", "Chosen on validation to maximise fail-class F1"],
            ["Accuracy", f"{ct['accuracy']:.3f}", "Share of correct pass/fail calls"],
            ["Balanced accuracy", f"{ct['balanced_accuracy']:.3f}", "Accuracy averaged over both classes"],
            ["Fail precision", f"{ct['fail_precision']:.3f}", "Of students flagged, share who actually failed"],
            ["Fail recall", f"{ct['fail_recall']:.3f}", "Of students who failed, share we flagged early"],
            ["Fail F1", f"{ct['fail_f1']:.3f}", "Balance of precision and recall"],
            ["ROC-AUC", f"{ct['roc_auc']:.3f}", "Ranking quality across all thresholds"],
            ["PR-AUC (fail)", f"{ct['pr_auc_fail']:.3f}", f"Base rate is {ct['fail_rate']:.1%}"],
            ["Brier score", f"{ct['brier']:.4f} (uncalibrated {clf['test_brier_uncalibrated']:.4f})", "Probability accuracy; lower is better"],
        ],
    ))
    out.append("\nConfusion matrix (test):\n")
    out.append(_table(
        ["", "Actual fail", "Actual pass"],
        [["Predicted fail", cm["predicted_fail"][0], cm["predicted_fail"][1]],
         ["Predicted pass", cm["predicted_pass"][0], cm["predicted_pass"][1]]],
    ))
    out.append(f"\nThe expected-marks model (score ≥ pass mark) and the final pass probability agree on {clf['regression_classifier_agreement']:.1%} "
               "of test cases. Disagreements occur near the pass mark, where the app shows the uncertainty band.\n")
    out.append("Calibration (test):\n")
    out.append(_table(
        ["P(pass) bin", "Mean predicted", "Observed pass rate", "n"],
        [[b["bin"], f"{b['mean_predicted']:.2f}", f"{b['observed_pass_rate']:.2f}", b["count"]] for b in clf["calibration_bins"]],
    ))

    out.append("\n## 4. Explainability\n")
    out.append(f"Method: {xai['method']} with {xai['background_rows']} background rows. Additivity check "
               f"(base value + contributions − prediction): max error {xai['additivity_max_error']:.2e}. "
               f"Cost ≈ {xai['seconds_per_explanation'] * 1000:.0f} ms per explanation.\n")
    out.append(_table(
        ["Feature", "Mean |contribution| (marks)", "Direction"],
        [[LABELS.get(e["feature"], e["feature"]), f"{e['mean_abs_contribution']:.2f}",
          ("higher → higher score" if e.get("direction", 0) > 0.2 else "higher → lower score" if e.get("direction", 0) < -0.2 else "mixed / categorical")]
         for e in xai["global_importance"]],
    ))
    out.append("\nContributions describe associations the model learned, not proven causes. The app words "
               "explanations accordingly (\"is supporting / holding back your prediction\").\n")

    out.append("## 5. Limitations\n")
    out.append("- Trained on synthetic data; real cohorts will differ in distributions and relationships.\n"
               "- Inputs are partly self-reported (study hours) and can be inaccurate.\n"
               "- The model predicts one subject at a time; correlations across a student's subjects are not modelled.\n"
               "- Probabilities are calibrated on the validation split; recalibrate whenever the model is retrained.\n"
               "- Monitor performance per subject type and cohort after deployment and retrain each semester.\n")
    path.write_text("\n".join(out), encoding="utf-8")
