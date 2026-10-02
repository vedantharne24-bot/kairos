from __future__ import annotations

import logging
import sys


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=level.upper(),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        stream=sys.stdout,
        force=True,
    )
    for noisy in ("shap", "numba", "matplotlib"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
