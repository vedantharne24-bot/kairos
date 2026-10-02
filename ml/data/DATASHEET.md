# Datasheet — `academic_synthetic_v1.csv`

## Motivation
Built so the complete prediction pipeline (cleaning → validation → training → evaluation → explanation → serving) can be
developed, tested and demonstrated **before** an institution provides real, consented records. It is **synthetic**: no row
describes a real person, and models trained on it must not be used to make claims about real students.

## Composition
* 8,455 raw rows (8,380 after cleaning): one row per *student × subject*, 1,500 simulated students with 5–6 subjects each,
  drawn from 18 typical B.Tech Computer Engineering subjects (theory / programming / mathematical).
* Columns: `record_id, student_id, subject_code, subject_name, subject_category, internal_pct, internal_trend, attendance_pct,
  assignment_completion_pct, study_hours_per_week, previous_sem_pct, prerequisite_pct, lab_pct, final_exam_score, passed`.
* Target: `final_exam_score` (0–100, integer); `passed` = score ≥ 40. Mean 55.9, SD 15.1, fail rate 13.2%.

## Generative process (`kairos_ml/datasets/synthetic.py`, seed 42)
* Latent traits per student: `ability`, `diligence` ~ bivariate normal (ρ = 0.35); 7% chronic absentees; per-subject aptitude ≈ 0.8·ability + noise.
* Observables are noisy functions of the traits: attendance (binomial over 28–45 lectures), assignments (binomial over 4–10),
  log-normal weekly study hours, internal marks quantised to /30, trend between assessments (missing for 25% — single assessment so far),
  lab marks for lab subjects only, prerequisite marks for 85% of subjects that have one, previous-semester %.
* Final score: linear in internal, previous-semester and prerequisite marks; **non-linear** attendance effect (−0.35/pt below 75%,
  small gains to 92%); diminishing returns on study hours (larger for students with internal < 55%); subject difficulty;
  an **unobserved** aptitude term; exam-day noise (σ = 6.5). These choices make the problem realistically imperfect (test R² ≈ 0.77).

## Injected data-quality defects (to exercise cleaning/validation)
Exact duplicates (0.6%), impossible attendance (104.5–150%), impossible study hours (−2, 95), internal marks of 120%, valid outliers
(30–42 h/week), MCAR missing values (1–4% per column), inconsistent category labels (3%), missing targets (0.3%).

## Intended use
Development, automated tests, demonstrations and teaching. **Not** for real decisions about students.

## Replacing it with real data
Export records with the same columns (one row per student × subject, features as known *before* the final exam, plus the actual
score) — e.g. via `python -m app.cli export-training-data` once students record their results — then train with
`python -m kairos_ml.training.train --data <file>`. Obtain institutional approval and student consent, pseudonymise identifiers,
and keep exports out of version control (`ml/data/raw/institutional_*.csv` is git-ignored).
