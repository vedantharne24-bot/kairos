# ML documentation

> **Synthetic data notice.** The shipped model (`kairos-v1.0.0`) is trained on a reproducible synthetic dataset built for
> development and demonstration ([datasheet](../ml/data/DATASHEET.md)). Every number below describes how well the pipeline
> recovers relationships *encoded in that dataset*. None of it is evidence of accuracy for real students.

The machine-generated report for the shipped model is at
[`ml/models/kairos-v1.0.0/evaluation_report.md`](../ml/models/kairos-v1.0.0/evaluation_report.md); the same metadata is
served by `GET /api/v1/ml/model-card` and rendered at `/model` in the app.

## 1. Problem formulation

* **Unit of prediction:** one student × one subject, for the current semester, using data available mid-semester.
* **Targets:** the end-semester exam score (0–100, regression) and pass/fail at the pass mark of 40 (classification).
* **Outputs shown to students:** expected marks, an 80% "likely range", the probability of passing, a risk level and an
  explanation. A credit-weighted overall score and the probability of clearing every subject are derived from the subject results.

## 2. Pipeline

```
DATA COLLECTION → CLEANING → VALIDATION → FEATURES → GROUPED SPLIT → MODEL SELECTION (CV) → TUNING
   → CALIBRATION → PASS-PROBABILITY ENSEMBLE → CONFORMAL INTERVAL → TEST EVALUATION → SHAP → ARTIFACT → API
```

| Stage | Code | What happens |
|---|---|---|
| Collection | `datasets/synthetic.py` or `--data export.csv` | Synthetic generator (seeded) or an institutional export with the same columns |
| Cleaning | `preprocessing/cleaning.py` | Normalise category labels; drop exact duplicates; impossible values → missing (not clipped — 105% could be 100% or 10.5%); cap implausible-but-valid outliers at a soft maximum; drop rows without a target; recompute the pass label |
| Validation | `preprocessing/validation.py` | Raw report (informational) and a strict post-clean gate: schema, domains, label consistency, class balance, max 10% missing per required feature, no duplicates |
| Features | `features.py` | The **feature contract** (names, units, ranges, required/actionable flags) shared by training, the backend feature builder and the demo endpoint |
| Split | `training/train.py` | `GroupShuffleSplit` by `student_id`: 70% train / 15% validation / 15% test, asserted disjoint |
| Selection | `training/candidates.py` | 5-fold `GroupKFold` CV over candidate families (+ baselines that can never win) |
| Tuning | `RandomizedSearchCV` (15 iterations, grouped CV) | Applied to the winning family; kept only if it beats the defaults |
| Calibration | `CalibratedClassifierCV(FrozenEstimator)` | Sigmoid vs isotonic chosen by Brier on one half of validation, refit on all of validation |
| Ensemble | `evaluation/metrics.py::regression_pass_probability` | Final P(pass) = w·classifier + (1−w)·P(score + residual ≥ 40) using out-of-fold residuals; w chosen by validation log loss |
| Interval | split conformal | 80% quantile of absolute validation residuals with finite-sample correction |
| Evaluation | `evaluation/metrics.py`, `evaluation/report.py` | Test set touched once; regression, classification, calibration, coverage, agreement |
| Explanations | `inference/bundle.py` | Exact interventional Shapley values (`shap.explainers.Exact`) on raw features, 100 background rows |
| Artifact | `ml/models/<version>/` | `model.joblib` (bundle), `metadata.json`, `evaluation_report.md` |

Preprocessing (median imputation with missing-value indicators, one-hot subject type, scaling for linear models) is fitted
**inside** each model pipeline, so cross-validation never leaks statistics from validation folds.

## 3. Features

| Feature | Unit | Required | Actionable | Notes |
|---|---|---|---|---|
| `internal_pct` | % | ✓ | ✓ | Σ marks / Σ maximum over unit tests, mid-sem, quizzes |
| `internal_trend` | pts |  |  | Latest − earliest internal assessment % (needs ≥ 2) |
| `attendance_pct` | % | ✓ | ✓ | Latest cumulative attended / held |
| `assignment_completion_pct` | % | ✓ | ✓ | Latest cumulative completed / given |
| `study_hours_per_week` | h | ✓ | ✓ | Study log over 14 days, blended with the self-reported estimate for days before logging began; soft max 25 |
| `previous_sem_pct` | % | ✓ |  | Most recent earlier semester; SGPA converted as (SGPA − 0.75) × 10 |
| `prerequisite_pct` | % |  |  | Exam % in the prerequisite subject |
| `lab_pct` | % |  | ✓ | Lab evaluations (subjects with a lab only) |
| `subject_category` | — | ✓ |  | theory / programming / mathematical |

**Leakage controls:** the final exam score is never an input; splits are grouped by student; imputation is fitted inside CV;
the `export-training-data` command uses the last prediction *before* each exam date, so real-data retraining cannot see post-exam information.

## 4. Model selection results (`kairos-v1.0.0`)

Expected marks — 5-fold GroupKFold on 5,863 training rows:

| Candidate | RMSE | MAE | R² |
|---|---|---|---|
| mean baseline | 15.05 | 11.91 | −0.005 |
| linear regression | 7.10 | 5.66 | 0.776 |
| ridge | 7.10 | 5.66 | 0.776 |
| random forest | 7.19 | 5.72 | 0.770 |
| hist gradient boosting | 7.12 | 5.68 | 0.774 |
| **gradient boosting** (selected, then tuned: depth 2, 407 trees, lr 0.074, subsample 0.89) | **7.04** | **5.61** | **0.780** |

Pass/fail — selected by **log loss** (a proper scoring rule: the probabilities are shown to students, so their accuracy
matters, not just ranking). Classifiers are not class-weighted; the fail/pass decision threshold is tuned instead.

| Candidate | Log loss | ROC-AUC | Brier |
|---|---|---|---|
| prior baseline | 0.386 | 0.500 | 0.113 |
| **logistic regression** (selected, C = 0.31) | **0.162** | **0.960** | **0.049** |
| random forest | 0.170 | 0.958 | 0.051 |
| hist gradient boosting | 0.176 | 0.957 | 0.054 |
| gradient boosting | 0.170 | 0.959 | 0.052 |

### Why an ensemble for the pass probability?

The linear classifier wins on average, but the gradient-boosting regressor captures non-linear effects the classifier
cannot (e.g. the attendance penalty below 75% combined with a falling test trend). In those regions the two can disagree
(in development a subject predicted at 43 marks received an 85% pass probability). The final probability therefore blends
the calibrated classifier with the probability implied by the regressor's out-of-fold error distribution. The weight is
chosen by **validation** log loss (w = 0.3 for the classifier) and confirmed on the untouched test set:

| Test log loss | Value |
|---|---|
| classifier only | 0.1679 |
| regression-implied only | 0.1694 |
| **ensemble** | **0.1674** |

## 5. Held-out test results (1,251 rows from unseen students)

**Regression**

| Metric | Model | Mean baseline | Meaning |
|---|---|---|---|
| MAE | 5.68 | 11.57 | Average miss in marks |
| RMSE | 7.13 | 14.97 | Penalises large misses |
| R² | 0.773 | −0.002 | Share of variance explained |
| Within ±5 / ±10 marks | 53.4% / 84.7% | 28.3% / 53.3% | Practical closeness |

Performance is consistent across subject types (MAE 5.65 theory, 5.68 programming, 5.72 mathematical).
The remaining error is deliberate: the generator includes aptitude not captured by any input and exam-day noise.

**Likely range:** ±8.8 marks; observed test coverage **79.1%** against an 80% target.

**Classification** (fail = positive class, flag when P(pass) < 0.62, threshold tuned on validation for fail-class F1):

| Metric | Value | Meaning |
|---|---|---|
| ROC-AUC | 0.946 | Ranking quality across thresholds |
| Fail recall | 0.716 | Of students who failed, share flagged in advance |
| Fail precision | 0.697 | Of students flagged, share who actually failed |
| Fail F1 | 0.707 | Balance of the two |
| Accuracy / balanced accuracy | 0.930 / 0.837 | Overall / class-balanced correctness |
| PR-AUC (fail) | 0.793 | vs a base rate of 11.8% |
| Brier | 0.049 | Probability accuracy (lower is better) |

Confusion matrix: 106 failures flagged, 42 missed, 46 false alarms, 1,057 correct passes.
Calibration bins are published in the model card; points lie close to the diagonal.

## 6. Explainability

* **Method:** exact interventional Shapley values computed with `shap.explainers.Exact` over the **raw** inputs (category encoded as a code
  and decoded inside the prediction function), so every contribution maps to a quantity the student recognises.
  `base value + Σ contributions = model output` holds to ~1e-13 (checked at training time and in tests).
* **Baseline:** the mean prediction over 100 training rows — presented as "a typical student in the reference data".
* **Cost:** ≈0.1 s per subject; computed for interactive predictions, lazily for bulk/backfilled ones.
* **Global importance (mean |SHAP|, marks):** internal marks 4.64 · attendance 2.09 · previous semester 1.99 · study hours 1.20 ·
  assignments 1.13 · prerequisite 1.08 · internal trend 0.71 · lab 0.68 · subject type 0.64.
* **Presentation rules** (`backend/app/ml/narrative.py`): contributions below 0.25 marks are "little effect"; missing inputs are pooled
  into one item ("filled with typical values"); wording says *supporting* / *holding back*, never *caused*; the overall explanation is the
  credit-weighted sum of subject contributions (still additive).
* **Partial dependence** curves for the actionable inputs are published in the model card (e.g. the attendance effect below 75%).

## 7. From model output to decisions

| Layer | Rule (defaults; admin-configurable) |
|---|---|
| Subject risk | HIGH if P(pass) < 0.70 or score < 45; MEDIUM if P(pass) < 0.90 or score < 60; else LOW |
| Overall risk | HIGH if P(pass all) < 0.50, ≥ 2 high-risk subjects, or overall < 45; MEDIUM if P(pass all) < 0.85 or any subject not low |
| Priority | 0.40·(1−P) + 0.25·gap to target + 0.15·exam urgency + 0.10·controllable deficits + 0.10·credit share |
| Recommendation impact | Model re-scores counterfactual inputs: +Δ study hours, 100% assignments, attendance if every remaining lecture is attended |
| Reliability | High ≥ 95% inputs present and internals recorded; Moderate ≥ 75%; else Low |

## 8. Serving

* `KairosModelBundle` (pickled with joblib) exposes `predict()` and `explain()`; the backend never re-implements model logic.
* `ModelRegistry` discovers artifacts in `MODEL_DIR`, upserts `model_versions` with test metrics, loads the active version at
  startup, and supports activation from the admin UI. Every prediction stores its `model_version_id`.
* `POST /ml/demo-predict` runs the same bundle on hypothetical inputs (rate-limited, nothing stored).

## 9. Retraining on real data

1. Students record actual results after exams (`PUT /students/me/results/{subject}`), creating labelled outcomes.
2. `python -m app.cli export-training-data` joins each result with the last prediction **before** that exam → CSV in the training schema.
3. `python -m kairos_ml.training.train --data ml/data/raw/institutional_export.csv --version kairos-v2026.12`.
4. Review the generated evaluation report (per-category metrics, calibration, coverage) — ideally with a fairness review across cohorts.
5. Activate the new version in **Admin → Models**; earlier predictions keep their original version for auditability.

## 10. Limitations and responsible use

* Synthetic training data (see top). Real cohorts will differ in distributions and relationships.
* Study hours are partly self-reported; logged sessions are preferred when available.
* Subjects are predicted independently; P(pass all) multiplies subject probabilities (conservative under positive correlation).
* Contributions and what-if results are associations, not causal effects; the UI says so wherever they appear.
* Probabilities are displayed with caps (">99%", "<1%") so nothing is presented as certain.
* Retrain and recalibrate each semester; monitor error by subject type and cohort.
