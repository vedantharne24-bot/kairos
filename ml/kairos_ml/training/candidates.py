"""Candidate model families and their tuning spaces.

Baselines (mean / prior) are evaluated for reference but never selected. Classifiers are not
class-weighted: their probabilities are shown to students, so they are selected by log loss (a proper
scoring rule), calibrated, and the fail/pass decision threshold is tuned explicitly instead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from scipy.stats import loguniform, randint, uniform
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import (
    GradientBoostingClassifier,
    GradientBoostingRegressor,
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.linear_model import LinearRegression, LogisticRegression, Ridge

from kairos_ml.config import RANDOM_SEED


@dataclass
class Candidate:
    name: str
    factory: Callable[[], Any]
    scale: bool
    baseline: bool = False
    search_space: dict[str, Any] = field(default_factory=dict)  # keys prefixed with "model__"


REGRESSION_CANDIDATES: list[Candidate] = [
    Candidate("mean_baseline", DummyRegressor, scale=False, baseline=True),
    Candidate("linear_regression", LinearRegression, scale=True),
    Candidate(
        "ridge", lambda: Ridge(alpha=1.0), scale=True,
        search_space={"model__alpha": loguniform(1e-2, 1e2)},
    ),
    Candidate(
        "random_forest",
        lambda: RandomForestRegressor(
            n_estimators=300, min_samples_leaf=5, max_features=0.6, n_jobs=-1, random_state=RANDOM_SEED
        ),
        scale=False,
        search_space={
            "model__min_samples_leaf": randint(2, 20),
            "model__max_features": uniform(0.3, 0.6),
        },
    ),
    Candidate(
        "hist_gradient_boosting",
        lambda: HistGradientBoostingRegressor(
            learning_rate=0.05, max_iter=400, max_leaf_nodes=15, min_samples_leaf=30,
            l2_regularization=1.0, random_state=RANDOM_SEED,
        ),
        scale=False,
        search_space={
            "model__learning_rate": loguniform(0.02, 0.15),
            "model__max_iter": randint(150, 600),
            "model__max_leaf_nodes": randint(6, 31),
            "model__min_samples_leaf": randint(10, 80),
            "model__l2_regularization": loguniform(1e-2, 10),
        },
    ),
    Candidate(
        "gradient_boosting",
        lambda: GradientBoostingRegressor(
            n_estimators=400, learning_rate=0.05, max_depth=3, subsample=0.8, random_state=RANDOM_SEED
        ),
        scale=False,
        search_space={
            "model__learning_rate": loguniform(0.02, 0.15),
            "model__n_estimators": randint(150, 600),
            "model__max_depth": randint(2, 5),
            "model__subsample": uniform(0.6, 0.4),
        },
    ),
]

CLASSIFICATION_CANDIDATES: list[Candidate] = [
    Candidate("prior_baseline", lambda: DummyClassifier(strategy="prior"), scale=False, baseline=True),
    Candidate(
        "logistic_regression",
        lambda: LogisticRegression(max_iter=2000),
        scale=True,
        search_space={"model__C": loguniform(1e-2, 1e2)},
    ),
    Candidate(
        "random_forest",
        lambda: RandomForestClassifier(
            n_estimators=400, min_samples_leaf=5, n_jobs=-1, random_state=RANDOM_SEED,
        ),
        scale=False,
        search_space={
            "model__min_samples_leaf": randint(2, 25),
            "model__max_features": uniform(0.3, 0.6),
        },
    ),
    Candidate(
        "hist_gradient_boosting",
        lambda: HistGradientBoostingClassifier(
            learning_rate=0.05, max_iter=300, max_leaf_nodes=15, min_samples_leaf=30,
            l2_regularization=1.0, random_state=RANDOM_SEED,
        ),
        scale=False,
        search_space={
            "model__learning_rate": loguniform(0.02, 0.15),
            "model__max_iter": randint(100, 500),
            "model__max_leaf_nodes": randint(6, 31),
            "model__min_samples_leaf": randint(10, 80),
        },
    ),
    Candidate(
        "gradient_boosting",
        lambda: GradientBoostingClassifier(
            n_estimators=300, learning_rate=0.05, max_depth=3, subsample=0.8, random_state=RANDOM_SEED
        ),
        scale=False,
        search_space={
            "model__learning_rate": loguniform(0.02, 0.15),
            "model__n_estimators": randint(100, 500),
            "model__max_depth": randint(2, 5),
        },
    ),
]
