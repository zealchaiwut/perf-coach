"""Duration text rule (#2381). Mirrors RvWords.duration() in frontend/js/log-bundle.js:
under an hour "45 min", otherwise "1 h 05"."""
from __future__ import annotations


def format_duration(minutes) -> str | None:
    if minutes is None or minutes == "":
        return None
    try:
        m = int(round(float(minutes)))
    except (TypeError, ValueError):
        return None
    if m < 60:
        return f"{m} min"
    return f"{m // 60} h {m % 60:02d}"


def format_hours(hours) -> str | None:
    """Same rule, input in decimal hours (2.37 -> '2 h 22')."""
    return None if hours is None else format_duration(float(hours) * 60.0)
