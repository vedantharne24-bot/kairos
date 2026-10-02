"""Turns Shapley contributions into student-friendly factor descriptions.

Wording rule: contributions are associations learned by the model, never causes. Sentences say a
factor is "supporting" or "holding back" the prediction, not that it "caused" anything.
"""

from __future__ import annotations

from typing import Any

from kairos_ml.features import SPEC_BY_NAME

NEUTRAL_BAND = 0.25  # |contribution| below this many marks is reported as "little effect"
CATEGORY_TEXT = {"theory": "Theory", "programming": "Programming", "mathematical": "Mathematics-heavy"}


def _is_missing(value: Any) -> bool:
    return value is None or (isinstance(value, float) and value != value)


def display_value(feature: str, value: Any, snapshot: dict[str, Any] | None = None) -> str:
    snapshot = snapshot or {}
    if _is_missing(value):
        return "Not provided"
    if feature == "subject_category":
        return f"{CATEGORY_TEXT.get(str(value), str(value))} subject"
    if feature == "attendance_pct" and snapshot.get("_attendance"):
        attended, held = snapshot["_attendance"]
        return f"{attended}/{held} lectures ({value:.0f}%)"
    if feature == "assignment_completion_pct" and snapshot.get("_assignments"):
        done, total = snapshot["_assignments"]
        return f"{done}/{total} done ({value:.0f}%)"
    if feature == "study_hours_per_week":
        return f"{value:.1f} h/week"
    if feature == "internal_trend":
        return f"{value:+.1f} pts"
    return f"{value:.1f}%"


def _sentence(feature: str, value: Any, contribution: float, shown: str, ctx: dict[str, Any]) -> str:
    direction = "neutral" if abs(contribution) < NEUTRAL_BAND else ("up" if contribution > 0 else "down")
    label = SPEC_BY_NAME[feature].label
    if direction == "neutral":
        return f"{label} ({shown}) has little effect on this prediction right now."
    up = direction == "up"
    attendance_threshold = ctx.get("attendance_threshold", 75)
    if feature == "internal_pct":
        return (f"Your internal marks ({shown}) are supporting this prediction." if up else
                f"Your internal marks ({shown}) are holding this prediction back — they carry the most weight in the model.")
    if feature == "attendance_pct":
        if up:
            return f"Regular attendance ({shown}) is working in your favour."
        if value < attendance_threshold:
            return (f"Attendance of {shown} is below {attendance_threshold:.0f}%; in the reference data, scores fall "
                    "noticeably below that level.")
        return f"Attendance of {shown} is a little below the level linked with higher scores."
    if feature == "assignment_completion_pct":
        pending = ctx.get("pending_assignments", 0)
        if up:
            return f"Keeping up with assignments ({shown}) is helping."
        return (f"{pending} pending assignment{'s' if pending != 1 else ''} — completion of {shown} is pulling the prediction down."
                if pending else f"Assignment completion ({shown}) is pulling the prediction down.")
    if feature == "study_hours_per_week":
        typical = ctx.get("typical_study_hours")
        if up:
            return f"Your study time ({shown}) is above what's typical and is helping."
        text = f"{shown} of self-study is below the level associated with higher predicted scores"
        text += f" (typical: {typical:.1f} h/week)." if typical else "."
        own_average = ctx.get("own_previous_weekly_hours")
        if own_average and value is not None and own_average > value + 0.5:
            text += f" It is also below your own average of {own_average:.1f} h/week over the previous three weeks."
        return text
    if feature == "previous_sem_pct":
        return (f"Your previous semester result ({shown}) gives this prediction a solid base." if up else
                f"Your previous semester result ({shown}) lowers the starting point — it can't change now, "
                "but the factors you control can.")
    if feature == "prerequisite_pct":
        return (f"A strong result in the prerequisite subject ({shown}) helps." if up else
                f"The prerequisite subject result ({shown}) suggests some foundations may need revisiting.")
    if feature == "lab_pct":
        return (f"Practical/lab marks ({shown}) are supporting the prediction." if up else
                f"Practical/lab marks ({shown}) are slightly lowering it.")
    if feature == "internal_trend":
        return (f"Your internal marks are improving ({shown}) — that momentum helps." if up else
                f"Your internal marks have dipped ({shown}) since your first assessment.")
    if feature == "subject_category":
        return (f"{shown}s tend to score a little higher in the reference data." if up else
                f"{shown}s tend to score a little lower in the reference data.")
    return f"{label} ({shown}) {'supports' if up else 'lowers'} this prediction."


def factor_items(
    snapshot: dict[str, Any], contributions: dict[str, float], ctx: dict[str, Any]
) -> list[dict[str, Any]]:
    """Ordered factor list (largest effect first). Missing inputs are pooled into one item."""
    items: list[dict[str, Any]] = []
    missing_total, missing_labels = 0.0, []
    for feature, contribution in contributions.items():
        value = snapshot.get(feature)
        spec = SPEC_BY_NAME[feature]
        if _is_missing(value):
            missing_total += contribution
            if spec.required:
                missing_labels.append(spec.label.lower())
            continue
        shown = display_value(feature, value, snapshot)
        items.append({
            "feature": feature,
            "label": spec.label,
            "value": value if feature != "subject_category" else None,
            "display_value": shown,
            "contribution": round(contribution, 2),
            "direction": "neutral" if abs(contribution) < NEUTRAL_BAND else ("positive" if contribution > 0 else "negative"),
            "actionable": spec.actionable,
            "sentence": _sentence(feature, value, contribution, shown, ctx),
        })
    if abs(missing_total) >= 0.01:
        detail = (f"Missing: {', '.join(missing_labels)}. " if missing_labels else "")
        items.append({
            "feature": "missing_inputs",
            "label": "Inputs not provided",
            "value": None,
            "display_value": "Filled with typical values",
            "contribution": round(missing_total, 2),
            "direction": "neutral" if abs(missing_total) < NEUTRAL_BAND else ("positive" if missing_total > 0 else "negative"),
            "actionable": bool(missing_labels),
            "sentence": detail + "The model fills gaps with typical values; adding real data makes the estimate more reliable.",
        })
    items.sort(key=lambda item: abs(item["contribution"]), reverse=True)
    return items


def overall_summary(
    overall: float, low: float, high: float, top_positive: dict | None, top_negative: dict | None,
    focus_subject: str | None,
) -> str:
    parts = [f"Based on your current data, you are on track for about {overall:.0f}/100 "
             f"(likely between {low:.0f} and {high:.0f})."]
    if top_positive:
        parts.append(f"Strongest support: {top_positive['label'].lower()}.")
    if top_negative:
        parts.append(f"Holding you back most: {top_negative['label'].lower()}.")
    if focus_subject:
        parts.append(f"{focus_subject} needs your attention first.")
    return " ".join(parts)
