from __future__ import annotations

import threading
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import DomainValidationError
from app.core.thresholds import SETTING_BY_KEY, SETTING_DEFS, Thresholds
from app.models import AppSetting, User

_CACHE_SECONDS = 30
_cache: dict[str, Any] = {"at": 0.0, "value": None}
_lock = threading.Lock()


def clear_cache() -> None:
    with _lock:
        _cache["at"], _cache["value"] = 0.0, None


def _overrides(db: Session) -> dict[str, Any]:
    return {row.key: row.value for row in db.scalars(select(AppSetting))}


def get_thresholds(db: Session) -> Thresholds:
    with _lock:
        if _cache["value"] is not None and time.monotonic() - _cache["at"] < _CACHE_SECONDS:
            return _cache["value"]
    value = Thresholds.from_overrides(_overrides(db))
    with _lock:
        _cache["at"], _cache["value"] = time.monotonic(), value
    return value


def list_settings(db: Session) -> list[dict[str, Any]]:
    current = Thresholds.from_overrides(_overrides(db))
    return [
        {"key": d.key, "value": getattr(current, d.key), "default": d.default, "minimum": d.minimum,
         "maximum": d.maximum, "group": d.group, "label": d.label, "description": d.description,
         "is_integer": d.is_integer}
        for d in SETTING_DEFS
    ]


def update_settings(db: Session, updates: dict[str, float], user: User) -> list[dict[str, Any]]:
    errors = []
    for key, value in updates.items():
        definition = SETTING_BY_KEY.get(key)
        if definition is None:
            errors.append({"field": key, "message": "Unknown setting"})
        elif not definition.minimum <= value <= definition.maximum:
            errors.append({"field": key, "message": f"Must be between {definition.minimum:g} and {definition.maximum:g}"})
    merged = {**_overrides(db), **updates}
    th = Thresholds.from_overrides(merged)
    if th.risk_high_max_pass_probability > th.risk_medium_max_pass_probability:
        errors.append({"field": "risk_high_max_pass_probability", "message": "Must not exceed the medium-risk threshold"})
    if th.risk_high_max_score > th.risk_medium_max_score:
        errors.append({"field": "risk_high_max_score", "message": "Must not exceed the medium-risk score"})
    if th.attendance_critical_pct > th.attendance_warning_pct:
        errors.append({"field": "attendance_critical_pct", "message": "Must not exceed the warning threshold"})
    if th.prediction_drop_warning > th.prediction_drop_critical:
        errors.append({"field": "prediction_drop_warning", "message": "Must not exceed the critical drop"})
    if errors:
        raise DomainValidationError("Some settings are invalid.", details=errors)

    for key, value in updates.items():
        definition = SETTING_BY_KEY[key]
        stored = int(round(value)) if definition.is_integer else float(value)
        row = db.get(AppSetting, key)
        if row is None:
            db.add(AppSetting(key=key, value=stored, updated_by_id=user.id))
        else:
            row.value, row.updated_by_id = stored, user.id
    db.commit()
    clear_cache()
    return list_settings(db)
