"""Configurable decision thresholds.

Defaults live here (one place, documented); administrators override them at runtime through
``/api/v1/admin/settings`` (stored in the ``app_settings`` table).
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any


@dataclass(frozen=True)
class SettingDef:
    key: str
    default: float
    minimum: float
    maximum: float
    group: str
    label: str
    description: str
    is_integer: bool = False


SETTING_DEFS: tuple[SettingDef, ...] = (
    # Risk engine
    SettingDef("risk_high_max_pass_probability", 0.70, 0.3, 0.95, "Risk levels", "High risk below pass probability",
               "A subject is HIGH risk when its pass probability is below this value."),
    SettingDef("risk_high_max_score", 45, 30, 70, "Risk levels", "High risk below predicted score",
               "...or when its predicted score is below this many marks.", True),
    SettingDef("risk_medium_max_pass_probability", 0.90, 0.5, 0.99, "Risk levels", "Medium risk below pass probability",
               "A subject is MEDIUM risk when its pass probability is below this value."),
    SettingDef("risk_medium_max_score", 60, 40, 85, "Risk levels", "Medium risk below predicted score",
               "...or when its predicted score is below this many marks.", True),
    SettingDef("overall_high_max_all_pass_probability", 0.50, 0.1, 0.9, "Risk levels", "Overall high risk threshold",
               "Overall risk is HIGH when the chance of clearing every subject is below this value "
               "(or two or more subjects are high risk)."),
    SettingDef("overall_medium_max_all_pass_probability", 0.85, 0.3, 0.99, "Risk levels", "Overall medium risk threshold",
               "Overall risk is at least MEDIUM below this value or when any subject is medium/high risk."),
    # Early warnings
    SettingDef("attendance_warning_pct", 75, 50, 95, "Early warnings", "Attendance warning (%)",
               "Warn when a subject's attendance falls below this percentage.", True),
    SettingDef("attendance_critical_pct", 65, 40, 90, "Early warnings", "Attendance critical (%)",
               "Critical alert when attendance falls below this percentage.", True),
    SettingDef("assignment_warning_pct", 60, 20, 95, "Early warnings", "Assignment completion warning (%)",
               "Warn when assignment completion falls below this percentage.", True),
    SettingDef("prediction_drop_warning", 5, 1, 20, "Early warnings", "Subject drop warning (marks)",
               "Warn when a subject's predicted score drops by at least this many marks.", False),
    SettingDef("prediction_drop_critical", 10, 2, 30, "Early warnings", "Subject drop critical (marks)",
               "Critical alert when the drop is at least this large."),
    SettingDef("overall_drop_warning", 3, 1, 20, "Early warnings", "Overall drop warning (marks)",
               "Warn when the overall predicted score drops by at least this many marks."),
    SettingDef("study_drop_ratio", 0.5, 0.1, 0.9, "Early warnings", "Study activity drop ratio",
               "Warn when logged study time in the last 7 days is below this fraction of the previous 3-week average."),
    SettingDef("exam_approaching_days", 14, 3, 45, "Early warnings", "Exam approaching window (days)",
               "Remind about at-risk subjects whose exam is within this many days.", True),
    SettingDef("alert_cooldown_days", 7, 1, 30, "Early warnings", "Alert cooldown (days)",
               "The same alert is not repeated within this period unless its severity increases.", True),
    SettingDef("max_alerts_per_run", 5, 1, 20, "Early warnings", "Max alerts per prediction",
               "Upper limit on new alerts from a single prediction, most severe first.", True),
    # Prediction lifecycle
    SettingDef("recalc_coalesce_minutes", 10, 0, 120, "Predictions", "Coalesce window (minutes)",
               "Rapid successive recalculations within this window replace each other in the history.", True),
    SettingDef("change_internal_pct", 2, 0.5, 20, "Predictions", "Meaningful change: internal marks (pts)",
               "Recalculate automatically when internal marks change by at least this much."),
    SettingDef("change_attendance_pct", 2, 0.5, 20, "Predictions", "Meaningful change: attendance (pts)",
               "Recalculate automatically when attendance changes by at least this much."),
    SettingDef("change_assignment_pct", 5, 1, 50, "Predictions", "Meaningful change: assignments (pts)",
               "Recalculate automatically when assignment completion changes by at least this much."),
    SettingDef("change_study_hours", 1, 0.25, 10, "Predictions", "Meaningful change: study hours (h/week)",
               "Recalculate automatically when weekly study hours change by at least this much."),
    SettingDef("change_other_pct", 2, 0.5, 20, "Predictions", "Meaningful change: other marks (pts)",
               "Recalculate automatically when lab, previous-semester or prerequisite marks change this much."),
    # Faculty attention list
    SettingDef("attention_overall_drop", 5, 1, 30, "Faculty", "Attention: overall drop (marks)",
               "List a student for attention when their overall prediction dropped this much in 14 days."),
    SettingDef("attention_attendance_pct", 75, 40, 95, "Faculty", "Attention: average attendance (%)",
               "List a student for attention when their average attendance is below this.", True),
    # Reports
    SettingDef("report_frequency_days", 7, 1, 31, "Reports", "Report frequency (days)",
               "A new progress report is generated automatically once this many days have passed.", True),
)

SETTING_BY_KEY = {d.key: d for d in SETTING_DEFS}


@dataclass(frozen=True)
class Thresholds:
    risk_high_max_pass_probability: float
    risk_high_max_score: float
    risk_medium_max_pass_probability: float
    risk_medium_max_score: float
    overall_high_max_all_pass_probability: float
    overall_medium_max_all_pass_probability: float
    attendance_warning_pct: float
    attendance_critical_pct: float
    assignment_warning_pct: float
    prediction_drop_warning: float
    prediction_drop_critical: float
    overall_drop_warning: float
    study_drop_ratio: float
    exam_approaching_days: float
    alert_cooldown_days: float
    max_alerts_per_run: float
    recalc_coalesce_minutes: float
    change_internal_pct: float
    change_attendance_pct: float
    change_assignment_pct: float
    change_study_hours: float
    change_other_pct: float
    attention_overall_drop: float
    attention_attendance_pct: float
    report_frequency_days: float

    @classmethod
    def from_overrides(cls, overrides: dict[str, Any]) -> "Thresholds":
        values = {}
        for f in fields(cls):
            definition = SETTING_BY_KEY[f.name]
            raw = overrides.get(f.name, definition.default)
            try:
                value = float(raw)
            except (TypeError, ValueError):
                value = definition.default
            values[f.name] = min(max(value, definition.minimum), definition.maximum)
        return cls(**values)

    @classmethod
    def defaults(cls) -> "Thresholds":
        return cls.from_overrides({})
