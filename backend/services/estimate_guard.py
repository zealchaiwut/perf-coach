"""Marathon estimate guard (#2057).

For an A marathon the race-day estimate may not be faster than
``GUARD_FACTOR`` x the best marathon-equivalent result of the last
``GUARD_WINDOW_DAYS`` days, unless a run of ``LONG_RUN_KM`` or more has been
logged since that result.  Pure functions; callers pass in the data.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Iterable, Optional

GUARD_FACTOR = 0.9
GUARD_WINDOW_DAYS = 120
LONG_RUN_KM = 30.0
MARATHON_KM = 42.195
NOTE = "Capped by recent results"


def is_a_marathon(priority: Optional[str], distance_km: Optional[float]) -> bool:
    if str(priority or "").upper() != "A" or distance_km is None:
        return False
    return 40.0 <= float(distance_km) <= 44.0


def apply_guard(
    est_sec: int,
    results: Iterable[tuple[date, float, int]],
    long_run_dates: Iterable[date],
    today: date,
    *,
    priority: Optional[str],
    distance_km: Optional[float],
) -> tuple[int, Optional[dict[str, Any]]]:
    """Return (possibly raised est_sec, guard info or None).

    ``results``: (race_date, distance_km, time_sec) of done races.
    ``long_run_dates``: dates of logged runs >= 30 km.
    """
    if not is_a_marathon(priority, distance_km):
        return est_sec, None
    cut = today - timedelta(days=GUARD_WINDOW_DAYS)
    best: Optional[tuple[int, date]] = None
    for d, km, sec in results:
        if d is None or not km or not sec or d < cut or d > today:
            continue
        eq = int(round(sec * ((MARATHON_KM / float(km)) ** 1.06)))
        if best is None or eq < best[0]:
            best = (eq, d)
    if best is None:
        return est_sec, None
    best_eq, best_date = best
    if any(ld > best_date for ld in long_run_dates):
        return est_sec, None
    floor = int(round(best_eq * GUARD_FACTOR))
    if est_sec >= floor:
        return est_sec, None
    return floor, {
        "applied": True,
        "note": NOTE,
        "uncapped_sec": int(est_sec),
        "floor_sec": floor,
        "best_equiv_sec": best_eq,
        "best_date": best_date.isoformat(),
        "factor": GUARD_FACTOR,
        "window_days": GUARD_WINDOW_DAYS,
        "long_run_km": LONG_RUN_KM,
    }
