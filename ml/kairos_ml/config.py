"""Paths and constants shared by every stage of the ML pipeline."""

from pathlib import Path

ML_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ML_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
MODELS_DIR = ML_ROOT / "models"

RANDOM_SEED = 42

# Marks out of 100 needed to pass a subject's end-semester exam. The classifier is trained
# against this value, so changing it requires retraining (it is stored in model metadata).
PASS_MARK = 40.0

DATASET_VERSION = "synthetic-v1"
DEFAULT_DATASET_FILE = RAW_DATA_DIR / f"academic_{DATASET_VERSION.replace('-', '_')}.csv"

# Coverage target of the split-conformal prediction interval shown to students ("likely range").
INTERVAL_COVERAGE = 0.80
