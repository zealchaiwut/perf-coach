"""Infer a run's subtype from its laps and HR while it is unreviewed (#2123).

Pure helpers: callers pass lap rows (objects/dicts with ``distance_km``,
``duration_seconds``/``moving_time_seconds``, ``avg_hr``). Never overrides a
stored ``run_subtype`` or a reviewed run.
"""
from __future__ import annotations

EASY_HR_MAX = 149       # steady at/under this avg HR => easy
MIN_LAPS = 3
FAST_SLOW_RATIO = 0.85  # a lap this much faster than its neighbour is "fast"


def _get(lap, key):
    return lap.get(key) if isinstance(lap, dict) else getattr(lap, key, None)


def _pace(lap):
    d, t = _get(lap, "distance_km"), _get(lap, "moving_time_seconds") or _get(lap, "duration_seconds")
    try:
        d, t = float(d), float(t)
    except (TypeError, ValueError):
        return None
    return t / d if d > 0 and t > 0 else None


def _alternates(paces) -> bool:
    """Fast/slow laps alternate: >=2 fast-to-slow switches around the median."""
    med = sorted(paces)[len(paces) // 2]
    flags = [p < med * FAST_SLOW_RATIO for p in paces]
    slow = [p > med * (2 - FAST_SLOW_RATIO) or p >= med * 0.99 for p in paces]
    seq = [("f" if f else "s") for f in flags]
    switches = sum(1 for a, b in zip(seq, seq[1:]) if a != b)
    return flags.count(True) >= 2 and any(slow) and switches >= 3


def infer_run_subtype(laps) -> str | None:
    """'interval' | 'easy' | None (unknown)."""
    laps = list(laps or [])
    if len(laps) < MIN_LAPS:
        return None
    paces = [_pace(l) for l in laps]
    if any(p is None for p in paces):
        return None
    if _alternates(paces):
        return "interval"
    hrs = [_get(l, "avg_hr") for l in laps]
    hrs = [h for h in hrs if h]
    if hrs and max(hrs) <= EASY_HR_MAX:
        return "easy"
    return None


def displayed_run_subtype(workout) -> str | None:
    """Stored subtype, else (unreviewed only) the inferred one."""
    stored = getattr(workout, "run_subtype", None)
    if stored:
        return stored
    if getattr(workout, "reviewed_at", None) is not None:
        return None
    if (getattr(workout, "workout_type", None) or "").lower() != "run":
        return None
    return infer_run_subtype(getattr(workout, "splits", None))
