"""Discovers trained model artifacts, registers them in ``model_versions`` and serves the active one."""

from __future__ import annotations

import json
import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import NotFoundError, ServiceUnavailableError
from app.models import ModelVersion
from kairos_ml.inference import KairosModelBundle, load_bundle
from kairos_ml.inference.bundle import Explanation

log = logging.getLogger("kairos.ml")


def _metric_summary(meta: dict[str, Any]) -> dict[str, Any]:
    reg, clf, interval = meta["regression"], meta["classification"], meta["interval"]
    return {
        "regression": {k: reg["test"][k] for k in ("mae", "rmse", "r2", "within_5_marks", "within_10_marks")},
        "regression_baseline": {k: reg["test_baseline_mean"][k] for k in ("mae", "rmse", "r2")},
        "classification": {k: clf["test"][k] for k in (
            "accuracy", "balanced_accuracy", "fail_precision", "fail_recall", "fail_f1", "roc_auc", "pr_auc_fail", "brier"
        )},
        "interval": {"halfwidth": interval["halfwidth"], "test_coverage": interval["test_coverage"],
                     "target_coverage": interval["target_coverage"]},
    }


class ModelRegistry:
    def __init__(self) -> None:
        self._bundle: KairosModelBundle | None = None
        self._version_id: int | None = None
        self._explain_lock = threading.Lock()

    @staticmethod
    def discover(model_dir: Path) -> list[tuple[Path, dict[str, Any]]]:
        found = []
        if not model_dir.exists():
            return found
        for directory in sorted(model_dir.iterdir()):
            artifact, metadata = directory / "model.joblib", directory / "metadata.json"
            if artifact.exists() and metadata.exists():
                found.append((artifact, json.loads(metadata.read_text(encoding="utf-8"))))
        return found

    def sync(self, db: Session) -> list[ModelVersion]:
        """Register every artifact on disk; returns all registered versions."""
        for artifact, meta in self.discover(get_settings().model_dir):
            row = db.scalar(select(ModelVersion).where(ModelVersion.version == meta["version"]))
            if row is None:
                row = ModelVersion(version=meta["version"])
                db.add(row)
            row.regression_algorithm = meta["regression"]["selected"]
            row.classification_algorithm = meta["classification"]["selected"]
            row.dataset_version = meta["dataset"]["version"]
            row.is_synthetic_data = bool(meta["dataset"].get("synthetic", True))
            row.trained_at = datetime.fromisoformat(meta["trained_at"]).replace(tzinfo=None)
            row.metrics = _metric_summary(meta)
            row.artifact_path = str(artifact)
        db.commit()
        return list(db.scalars(select(ModelVersion).order_by(ModelVersion.trained_at.desc())))

    def load(self, db: Session) -> None:
        versions = [v for v in self.sync(db) if Path(v.artifact_path).exists()]
        if not versions:
            log.error("No trained model found in %s. Run: python -m kairos_ml.training.train",
                      get_settings().model_dir)
            return
        wanted = get_settings().model_version
        chosen = next((v for v in versions if v.version == wanted), None) if wanted else None
        chosen = chosen or next((v for v in versions if v.is_active), None) or versions[0]
        self._activate(db, chosen)

    def activate(self, db: Session, version_id: int) -> ModelVersion:
        row = db.get(ModelVersion, version_id)
        if row is None or not Path(row.artifact_path).exists():
            raise NotFoundError("Model version not found or its artifact is missing.")
        self._activate(db, row)
        return row

    def _activate(self, db: Session, row: ModelVersion) -> None:
        bundle = load_bundle(row.artifact_path)
        db.execute(update(ModelVersion).values(is_active=False))
        row.is_active = True
        db.commit()
        self._bundle, self._version_id = bundle, row.id
        log.info("Active model: %s (%s / %s)", row.version, row.regression_algorithm, row.classification_algorithm)

    @property
    def is_loaded(self) -> bool:
        return self._bundle is not None

    @property
    def bundle(self) -> KairosModelBundle:
        if self._bundle is None:
            raise ServiceUnavailableError(
                "The prediction model is not available yet. An administrator needs to train it "
                "(python -m kairos_ml.training.train)."
            )
        return self._bundle

    @property
    def version_id(self) -> int:
        if self._version_id is None:
            raise ServiceUnavailableError("The prediction model is not available yet.")
        return self._version_id

    def predict(self, frame: pd.DataFrame | list[dict]) -> pd.DataFrame:
        return self.bundle.predict(frame)

    def explain(self, frame: pd.DataFrame | list[dict]) -> list[Explanation]:
        with self._explain_lock:
            return self.bundle.explain(frame)

    def reference_value(self, feature: str, quantile: int = 50) -> float | None:
        reference = self.bundle.metadata.get("reference_distribution", {}).get(feature)
        return None if reference is None else reference.get(str(quantile))


registry = ModelRegistry()
