from __future__ import annotations

import logging
import sys


def configure_logging(level: str) -> None:
    # Windows consoles default to a legacy code page; never let a non-ASCII log line (names, dashes in
    # alert titles) raise inside a logging call.
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        try:
            reconfigure(encoding="utf-8", errors="backslashreplace")
        except (ValueError, OSError):
            pass
    logging.basicConfig(
        level=level.upper(),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        stream=sys.stdout,
        force=True,
    )
    for noisy in ("shap", "numba", "matplotlib"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
