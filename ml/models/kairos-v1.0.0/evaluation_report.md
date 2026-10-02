# Model evaluation report — `kairos-v1.0.0`

Trained 2026-10-02T16:52:08+00:00 in 69.8 s · pass mark 40/100

> **Synthetic data notice.** This model was trained on a reproducible synthetic dataset built for development and demonstration. Its metrics describe how well the pipeline recovers the relationships encoded in that dataset — they are **not** evidence of accuracy on any real student population. Retrain on institutional records before real use.

## 1. Data

| Item | Value |
|---|---|
| Dataset | `academic_synthetic_v1.csv` (synthetic-v1) |
| SHA-256 | `8e73442dcefedd38…` |
| Rows raw → clean | 8455 → 8380 |
| Students | 1500 |
| Split | train 5863 / validation 1266 / test 1251 rows |
| Split strategy | GroupShuffleSplit by student_id (70/15/15) |
| Target mean / fail rate | 55.9 / 13.2% |

**Cleaning actions:** 50 duplicates removed; 252 category labels normalised; 25 rows without a target dropped; impossible values set to missing: {'internal_pct': 15, 'attendance_pct': 25, 'study_hours_per_week': 21}; outliers capped: {'study_hours_per_week': 16}.

Splitting is grouped by student so that no student's subjects appear in both training and evaluation data — otherwise the model could memorise a student's general ability and the test score would be optimistic (leakage). The final exam score is the target and is never used as an input.

## 2. Model selection (5-fold GroupKFold on the training set)

### Expected marks — regression

| Model | RMSE | MAE | R² | Fit time (s) |
|---|---|---|---|---|
| mean_baseline (baseline) | 15.05 ± 0.39 | 11.91 | -0.005 | 0.06 |
| linear_regression | 7.10 ± 0.09 | 5.66 | 0.776 | 0.07 |
| ridge | 7.10 ± 0.09 | 5.66 | 0.776 | 0.06 |
| random_forest | 7.19 ± 0.10 | 5.72 | 0.770 | 1.86 |
| hist_gradient_boosting | 7.12 ± 0.13 | 5.68 | 0.774 | 2.29 |
| **gradient_boosting** | 7.04 ± 0.10 | 5.61 | 0.780 | 8.24 |

Selected **gradient_boosting** (lowest cross-validated RMSE). Randomised search improved it further with {'learning_rate': 0.07423304665511389, 'max_depth': 2, 'n_estimators': 407, 'subsample': 0.8887995089067299}.

### Pass / fail — classification

| Model | Log loss | ROC-AUC | Brier | Balanced acc. | Fit time (s) |
|---|---|---|---|---|---|
| prior_baseline (baseline) | 0.3862 ± 0.0159 | 0.500 | 0.1130 | 0.500 | 0.09 |
| **logistic_regression** | 0.1620 ± 0.0171 | 0.960 | 0.0493 | 0.811 | 0.14 |
| random_forest | 0.1704 ± 0.0135 | 0.958 | 0.0514 | 0.786 | 2.96 |
| hist_gradient_boosting | 0.1759 ± 0.0191 | 0.957 | 0.0540 | 0.804 | 2.05 |
| gradient_boosting | 0.1704 ± 0.0183 | 0.959 | 0.0515 | 0.815 | 6.64 |

Selected **logistic_regression** (lowest cross-validated log loss — a proper scoring rule: students see these probabilities, so their accuracy matters, not just their ranking). Probabilities were calibrated with **sigmoid** scaling on the validation set (chosen by Brier score: sigmoid 0.0419, isotonic 0.0424).

### Pass-probability ensemble

The final pass probability blends the calibrated classifier (weight **0.3**) with the probability implied by the expected-marks model and its out-of-fold error distribution (weight chosen by validation log loss). This keeps both outputs consistent where a single model misses non-linear effects.

| Test log loss | Value |
|---|---|
| classifier only | 0.1679 |
| regression implied only | 0.1694 |
| ensemble | 0.1674 |

## 3. Held-out test results

### Regression

| Metric | Model | Mean baseline | Meaning |
|---|---|---|---|
| MAE | 5.68 | 11.57 | Average absolute error in marks |
| RMSE | 7.13 | 14.97 | Penalises large misses more heavily |
| R² | 0.773 | -0.002 | Share of score variance explained |
| Within ±5 marks | 53.4% | 28.3% | Predictions close to the actual mark |
| Within ±10 marks | 84.7% | 53.3% |  |

On unseen students the model is off by **5.7 marks on average**, versus 11.6 for always predicting the class average. It explains 77% of the variation in exam scores; the rest reflects exam-day variation and factors the inputs do not capture (by construction the synthetic data contains such unobserved factors).

| Subject type | n | MAE | RMSE | R² |
|---|---|---|---|---|
| theory | 604 | 5.65 | 7.10 | 0.760 |
| programming | 277 | 5.68 | 7.07 | 0.790 |
| mathematical | 370 | 5.72 | 7.21 | 0.767 |

**Likely range.** A split-conformal interval of ±8.8 marks targets 80% coverage; observed test coverage was **79.1%**. This is the band students see around their predicted score.

### Classification (fail = positive class)

| Metric | Value | Meaning |
|---|---|---|
| Decision threshold | P(pass) < 0.62 | Chosen on validation to maximise fail-class F1 |
| Accuracy | 0.930 | Share of correct pass/fail calls |
| Balanced accuracy | 0.837 | Accuracy averaged over both classes |
| Fail precision | 0.697 | Of students flagged, share who actually failed |
| Fail recall | 0.716 | Of students who failed, share we flagged early |
| Fail F1 | 0.707 | Balance of precision and recall |
| ROC-AUC | 0.946 | Ranking quality across all thresholds |
| PR-AUC (fail) | 0.793 | Base rate is 11.8% |
| Brier score | 0.0494 (uncalibrated 0.0496) | Probability accuracy; lower is better |

Confusion matrix (test):

|  | Actual fail | Actual pass |
|---|---|---|
| Predicted fail | 106 | 46 |
| Predicted pass | 42 | 1057 |

The expected-marks model (score ≥ pass mark) and the final pass probability agree on 97.1% of test cases. Disagreements occur near the pass mark, where the app shows the uncertainty band.

Calibration (test):

| P(pass) bin | Mean predicted | Observed pass rate | n |
|---|---|---|---|
| 0.0-0.1 | 0.03 | 0.02 | 51 |
| 0.1-0.2 | 0.15 | 0.07 | 14 |
| 0.2-0.3 | 0.26 | 0.39 | 18 |
| 0.3-0.4 | 0.35 | 0.50 | 16 |
| 0.4-0.5 | 0.45 | 0.56 | 18 |
| 0.5-0.6 | 0.56 | 0.48 | 27 |
| 0.6-0.7 | 0.65 | 0.83 | 35 |
| 0.7-0.8 | 0.75 | 0.81 | 53 |
| 0.8-0.9 | 0.86 | 0.87 | 99 |
| 0.9-1.0 | 0.98 | 0.98 | 920 |

## 4. Explainability

Method: Exact interventional Shapley values (shap.explainers.Exact) on raw features with 100 background rows. Additivity check (base value + contributions − prediction): max error 2.56e-13. Cost ≈ 108 ms per explanation.

| Feature | Mean |contribution| (marks) | Direction |
|---|---|---|
| Internal marks | 4.64 | higher → higher score |
| Attendance | 2.09 | higher → higher score |
| Previous semester | 1.99 | higher → higher score |
| Study hours / week | 1.20 | higher → higher score |
| Assignment completion | 1.13 | higher → higher score |
| Prerequisite subject | 1.08 | higher → higher score |
| Internal marks trend | 0.71 | higher → higher score |
| Practical / lab | 0.68 | higher → higher score |
| Subject type | 0.64 | mixed / categorical |

Contributions describe associations the model learned, not proven causes. The app words explanations accordingly ("is supporting / holding back your prediction").

## 5. Limitations

- Trained on synthetic data; real cohorts will differ in distributions and relationships.
- Inputs are partly self-reported (study hours) and can be inaccurate.
- The model predicts one subject at a time; correlations across a student's subjects are not modelled.
- Probabilities are calibrated on the validation split; recalibrate whenever the model is retrained.
- Monitor performance per subject type and cohort after deployment and retrain each semester.
