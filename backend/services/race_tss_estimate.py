"""V3-1 race TSS: hours × IF² × 100 from planned RPE (one source).

Legacy distance-based IF lives in ``race_day_tss`` and is re-exported here so
weekly rollups and V3 share one import path. New callers use
``estimate_race_tss``.
"""
from __future__ import annotations

from typing import Any, Optional

from backend.services.race_day_tss import (  # noqa: F401 — one source for callers
    compute_race_day_tss,
    intensity_factor_for_distance,
    logged_race_tss,
    race_week_payload,
    races_in_week,
)

# RPE → intensity factor. RPE 8 is distance-dependent (marathon 0.80 else 0.84).
_RPE_IF = {
    5: 0.72,
    6: 0.76,
    7: 0.80,
    9: 0.90,
    10: 0.95,
}
_MARATHON_KM = 40.0
_HALF_KM = 19.0


def default_planned_rpe(race) -> int:
    """Defaults when planned_rpe is null: A marathon 8, A or B half 9, C 6."""
    pri = str(getattr(race, "priority", None) or "A").upper()
    if pri == "C":
        return 6
    km = float(getattr(race, "distance_km", None) or 0)
    if km >= _MARATHON_KM:
        return 8
    return 9


def resolved_planned_rpe(race) -> int:
    raw = getattr(race, "planned_rpe", None)
    if raw is not None:
        try:
            val = int(raw)
        except (TypeError, ValueError):
            val = 0
        if 1 <= val <= 10:
            return val
    return default_planned_rpe(race)


def if_from_planned_rpe(rpe: int, distance_km: Optional[float]) -> float:
    rpe = int(rpe)
    if rpe <= 4:
        return 0.68
    if rpe == 8:
        km = float(distance_km or 0)
        return 0.80 if km >= _MARATHON_KM else 0.84
    if rpe in _RPE_IF:
        return _RPE_IF[rpe]
    return 0.80


def _hours_for_estimate(race, status_estimate_sec: Optional[int], rpe: int) -> Optional[float]:
    """Time = target when RPE ≤ 7, else the all-out Status estimate."""
    if rpe <= 7:
        goal = getattr(race, "goal_time_seconds", None)
        if goal:
            return int(goal) / 3600.0
        if status_estimate_sec:
            return int(status_estimate_sec) / 3600.0
        return None
    if status_estimate_sec:
        return int(status_estimate_sec) / 3600.0
    goal = getattr(race, "goal_time_seconds", None)
    if goal:
        return int(goal) / 3600.0
    return None


def estimate_race_tss(
    race,
    status_estimate_sec: Optional[int] = None,
    *,
    session=None,
    workouts=None,
) -> dict[str, Any]:
    """hours × IF² × 100. Done races return logged workout TSS."""
    if getattr(race, "status", None) == "done" and session is not None:
        user_id = getattr(race, "user_id", None)
        actual = logged_race_tss(session, user_id, race, workouts=workouts)
        if actual is not None:
            return {
                "tss": int(round(actual)),
                "tss_raw": float(actual),
                "source": "logged",
                "if": None,
                "hours": None,
                "planned_rpe": resolved_planned_rpe(race),
            }
    km = getattr(race, "distance_km", None)
    if km is None or float(km) <= 0:
        return {"tss": None, "reason": "distance required", "source": "estimate"}
    rpe = resolved_planned_rpe(race)
    if_val = if_from_planned_rpe(rpe, float(km))
    hours = _hours_for_estimate(race, status_estimate_sec, rpe)
    if hours is None or hours <= 0:
        return {
            "tss": None,
            "reason": "duration unknown",
            "if": if_val,
            "planned_rpe": rpe,
            "source": "estimate",
        }
    raw = hours * (if_val ** 2) * 100.0
    return {
        "tss": int(round(raw)),
        "tss_raw": round(raw, 1),
        "if": round(if_val, 3),
        "hours": round(hours, 4),
        "planned_rpe": rpe,
        "source": "estimate",
    }


def v3_race_payload_fields(
    race,
    *,
    status_estimate_sec: Optional[int] = None,
    session=None,
    workouts=None,
) -> dict[str, Any]:
    """Fields every V3 race card / list row carries."""
    pri = str(getattr(race, "priority", None) or "A").upper()
    est_sec = None if pri == "C" else status_estimate_sec
    tss = estimate_race_tss(
        race, est_sec, session=session, workouts=workouts
    )
    done = getattr(race, "status", None) == "done"
    actual = getattr(race, "actual_time_seconds", None)
    return {
        "priority": pri,
        "planned_rpe": resolved_planned_rpe(race),
        "target_sec": int(race.goal_time_seconds) if race.goal_time_seconds else None,
        "status_estimate_sec": est_sec,
        "race_tss_estimate": tss.get("tss"),
        "race_tss_source": tss.get("source"),
        "done": done,
        "result_sec": int(actual) if actual is not None else None,
    }
