"""Reproducible SYNTHETIC academic dataset for development and demonstration.

This data does NOT describe any real student population. It exists so the full pipeline can be
built, tested and demonstrated before an institution supplies real (consented, anonymised)
records. Replace it with an export of real historical data for production use
(see ``ml/data/DATASHEET.md``).

Generative story (per student x subject row)
-------------------------------------------
* Each student has two correlated latent traits: ``ability`` and ``diligence`` (r = 0.35),
  plus a per-subject aptitude around their ability.
* Observable signals (attendance, assignments, study hours, internal marks, lab marks,
  previous-semester and prerequisite marks) are noisy functions of those traits.
* The final exam score depends on the observables with non-linear effects: an attendance
  penalty below 75 %, diminishing returns on study hours (larger for weaker students),
  subject difficulty, an unobserved aptitude component and exam-day noise.
* Realistic data-quality defects are injected (duplicates, impossible values, missing values,
  inconsistent category labels, missing targets) so cleaning and validation are exercised.

Usage::

    python -m kairos_ml.datasets.synthetic --students 1500 --seed 42
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from kairos_ml.config import DEFAULT_DATASET_FILE, PASS_MARK, RANDOM_SEED
from kairos_ml.features import PASS_LABEL, TARGET


@dataclass(frozen=True)
class SyntheticSubject:
    code: str
    name: str
    category: str
    difficulty: float  # roughly -0.5 (easy) .. 0.8 (hard)
    has_lab: bool
    has_prerequisite: bool


SUBJECT_CATALOG: tuple[SyntheticSubject, ...] = (
    SyntheticSubject("DSA", "Data Structures & Algorithms", "programming", 0.35, True, True),
    SyntheticSubject("OOP", "Object Oriented Programming", "programming", 0.00, True, True),
    SyntheticSubject("DBMS", "Database Management Systems", "theory", 0.05, True, True),
    SyntheticSubject("OS", "Operating Systems", "theory", 0.45, True, True),
    SyntheticSubject("CN", "Computer Networks", "theory", 0.30, True, True),
    SyntheticSubject("TOC", "Theory of Computation", "mathematical", 0.75, False, True),
    SyntheticSubject("ML", "Machine Learning", "mathematical", 0.40, True, True),
    SyntheticSubject("SE", "Software Engineering", "theory", -0.45, False, False),
    SyntheticSubject("DM", "Discrete Mathematics", "mathematical", 0.50, False, False),
    SyntheticSubject("EM3", "Engineering Mathematics III", "mathematical", 0.65, False, True),
    SyntheticSubject("COA", "Computer Organization & Architecture", "theory", 0.35, False, True),
    SyntheticSubject("DAA", "Design & Analysis of Algorithms", "mathematical", 0.55, False, True),
    SyntheticSubject("WT", "Web Technology", "programming", -0.35, True, False),
    SyntheticSubject("AI", "Artificial Intelligence", "theory", 0.20, True, True),
    SyntheticSubject("CD", "Compiler Design", "theory", 0.60, True, True),
    SyntheticSubject("IS", "Information Security", "theory", 0.10, False, True),
    SyntheticSubject("CC", "Cloud Computing", "theory", -0.25, True, False),
    SyntheticSubject("DS", "Data Science", "programming", 0.15, True, True),
)


def _sigmoid(x: float) -> float:
    return float(1.0 / (1.0 + np.exp(-x)))


def _final_score(
    rng: np.random.Generator,
    *,
    internal: float,
    prev_sem: float,
    prereq_effective: float,
    attendance: float,
    hours: float,
    assignments: float,
    trend_true: float,
    lab: float | None,
    difficulty: float,
    aptitude: float,
) -> float:
    if attendance < 75:
        attendance_effect = -0.35 * (75 - attendance)
    else:
        attendance_effect = 0.12 * (min(attendance, 92) - 75)
    study_effect = 11.0 * np.log1p(hours) / np.log1p(8.0) * (1.3 if internal < 55 else 1.0)
    lab_effect = 0.05 * (lab - 68.0) if lab is not None else 0.0
    score = (
        6.0
        + 0.38 * internal
        + 0.14 * prev_sem
        + 0.10 * prereq_effective
        + attendance_effect
        + study_effect
        + 0.07 * assignments
        + 0.22 * trend_true
        + lab_effect
        - 4.5 * difficulty
        + 2.0 * aptitude  # not captured by any observed feature
        + rng.normal(0.0, 6.5)  # exam-day variation
    )
    return float(np.clip(round(score), 0, 100))


def generate(n_students: int = 1500, seed: int = RANDOM_SEED, inject_defects: bool = True) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    latent = rng.multivariate_normal([0.0, 0.0], [[1.0, 0.35], [0.35, 1.0]], size=n_students)
    ability, diligence = latent[:, 0], latent[:, 1]
    chronic_absentee = rng.random(n_students) < 0.07
    prev_sem = np.clip(62 + 9 * ability + 3.5 * diligence + rng.normal(0, 5, n_students), 35, 96)

    rows: list[dict] = []
    for i in range(n_students):
        n_subjects = int(rng.choice([5, 6], p=[0.4, 0.6]))
        for j in rng.choice(len(SUBJECT_CATALOG), size=n_subjects, replace=False):
            subject = SUBJECT_CATALOG[int(j)]
            aptitude = 0.8 * ability[i] + 0.6 * rng.normal()
            difficulty = subject.difficulty + rng.normal(0, 0.15)

            held = int(rng.integers(28, 46))
            attend_logit = 1.85 + 0.80 * diligence[i] - 0.15 * difficulty + rng.normal(0, 0.35)
            attend_logit -= 1.3 if chronic_absentee[i] else 0.0
            attendance = rng.binomial(held, _sigmoid(attend_logit)) / held * 100

            total_assignments = int(rng.integers(4, 11))
            p_complete = _sigmoid(1.4 + 1.1 * diligence[i] + rng.normal(0, 0.4))
            assignments = rng.binomial(total_assignments, p_complete) / total_assignments * 100

            hours = float(np.exp(1.0 + 0.38 * diligence[i] + 0.15 * difficulty + rng.normal(0, 0.38)))
            hours = round(hours * 2) / 2

            prereq = None
            if subject.has_prerequisite and rng.random() < 0.85:
                prereq = float(np.clip(58 + 11 * aptitude + 2 * diligence[i] + rng.normal(0, 9), 10, 100))
            prereq_effective = prereq if prereq is not None else 58 + 11 * aptitude

            preparation = (
                0.75 * aptitude + 0.30 * diligence[i] + 0.30 * (np.log1p(hours) - 1.35) - 0.35 * difficulty
            )
            internal_raw = float(np.clip(63 + 13 * preparation + rng.normal(0, 7.5), 0, 100))
            internal = round(internal_raw / 100 * 30) / 30 * 100  # internals are marked out of 30

            trend_true = 3.0 * (np.log1p(hours) - 1.35) + 1.5 * diligence[i] + rng.normal(0, 6)
            trend = trend_true if rng.random() > 0.25 else None  # only one assessment so far

            lab = None
            if subject.has_lab:
                lab = float(np.clip(68 + 7 * aptitude + 7 * diligence[i] + rng.normal(0, 7), 20, 100))

            score = _final_score(
                rng,
                internal=internal,
                prev_sem=float(prev_sem[i]),
                prereq_effective=prereq_effective,
                attendance=attendance,
                hours=hours,
                assignments=assignments,
                trend_true=trend_true,
                lab=lab,
                difficulty=difficulty,
                aptitude=aptitude,
            )
            rows.append(
                {
                    "student_id": f"S{i + 1:05d}",
                    "subject_code": subject.code,
                    "subject_name": subject.name,
                    "subject_category": subject.category,
                    "internal_pct": round(internal, 1),
                    "internal_trend": None if trend is None else round(float(trend), 1),
                    "attendance_pct": round(float(attendance), 1),
                    "assignment_completion_pct": round(float(assignments), 1),
                    "study_hours_per_week": hours,
                    "previous_sem_pct": round(float(prev_sem[i]), 1),
                    "prerequisite_pct": None if prereq is None else round(prereq, 1),
                    "lab_pct": None if lab is None else round(lab, 1),
                    TARGET: score,
                }
            )

    df = pd.DataFrame(rows)
    if inject_defects:
        df = _inject_defects(df, rng)
    df[PASS_LABEL] = (df[TARGET] >= PASS_MARK).astype("Int64").where(df[TARGET].notna())
    df.insert(0, "record_id", np.arange(1, len(df) + 1))
    return df


def _inject_defects(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Inject the kinds of defects found in real exported academic records."""
    df = df.copy()
    n = len(df)

    def pick(rate: float) -> np.ndarray:
        return rng.choice(n, size=max(1, int(n * rate)), replace=False)

    # Data-entry errors producing impossible values.
    df.loc[pick(0.003), "attendance_pct"] = rng.choice([104.5, 112.0, 150.0])
    df.loc[pick(0.0025), "study_hours_per_week"] = rng.choice([-2.0, 95.0])
    df.loc[pick(0.002), "internal_pct"] = 120.0
    # Valid-but-extreme outliers (capped at the plausible soft maximum during cleaning).
    df.loc[pick(0.002), "study_hours_per_week"] = rng.choice([30.0, 42.0])
    # Missing completely at random.
    for column, rate in (
        ("study_hours_per_week", 0.03),
        ("assignment_completion_pct", 0.02),
        ("previous_sem_pct", 0.04),
        ("attendance_pct", 0.01),
        ("internal_pct", 0.01),
    ):
        df.loc[pick(rate), column] = np.nan
    # Inconsistent category labels.
    messy = pick(0.03)
    df["subject_category"] = df["subject_category"].astype(object)
    df.loc[messy, "subject_category"] = [
        rng.choice([f" {c.title()}", c.upper(), f"{c} "]) for c in df.loc[messy, "subject_category"]
    ]
    # Students absent from the exam: target unknown.
    df.loc[pick(0.003), TARGET] = np.nan
    # Duplicate exports.
    duplicates = df.iloc[pick(0.006)]
    return pd.concat([df, duplicates], ignore_index=True)


def main(argv: list[str] | None = None) -> Path:
    parser = argparse.ArgumentParser(description="Generate the synthetic academic dataset.")
    parser.add_argument("--students", type=int, default=1500)
    parser.add_argument("--seed", type=int, default=RANDOM_SEED)
    parser.add_argument("--out", type=Path, default=DEFAULT_DATASET_FILE)
    args = parser.parse_args(argv)

    df = generate(n_students=args.students, seed=args.seed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out, index=False)
    valid = df[TARGET].dropna()
    print(
        f"Wrote {len(df)} rows ({df['student_id'].nunique()} students) to {args.out}\n"
        f"  final score mean={valid.mean():.1f} sd={valid.std():.1f} "
        f"fail rate={(valid < PASS_MARK).mean():.1%}"
    )
    return args.out


if __name__ == "__main__":
    main()
