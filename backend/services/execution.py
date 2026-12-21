"""#2273 execution owner: how closely the work reps of a done session hit the planned band.

Execution = share of work reps whose average power is within ±3% of the target band, or
whose pace is within ±5 s/km of it when there is no power (power first). Laps come from
the existing lap owners (workout_splits: Stryd laps / compute_manual_laps) and the ratio
per lap from lap_classify.classify_laps. Bands come from lap_classify.BANDS, never copied.
"""
from __future__ import annotations

from typing import Any, Optional

from backend.services import slot_catalog
from backend.services.lap_classify import BANDS, classify_laps

POWER_TOL = 0.03
PACE_TOL_S_KM = 5.0
WORK_FLOOR = 0.90  # a lap is a work rep when its ratio is at least 90% of the band's lower edge

# slot_catalog zone name -> lap_classify band name
_ZONE_BAND = {"easy": "easy", "steady": "steady", "tempo": "tempo", "threshold": "threshold", "vo2": "hard"}
# Planned RPE by zone, used when the plan carries none.
ZONE_PLAN_RPE = {"easy": 3, "steady": 4, "tempo": 6, "threshold": 7, "vo2": 8}


def band_range(zone: str) -> tuple[float, Optional[float]]:
    """(lower ratio, upper ratio or None) for a catalog zone."""
    name = _ZONE_BAND.get(zone, zone)
    for band, lo, hi in BANDS:
        if band == name:
            return lo, hi
    raise ValueError(f"unknown zone {zone!r}")


def execution_score(splits, prefs: dict, zone: str, planned_reps: Optional[int] = None) -> Optional[dict[str, Any]]:
    """Execution for the laps ``splits`` against ``zone``; None when it cannot be scored.

    ``prefs`` carries ftp_w / threshold_pace_seconds_per_km / threshold_hr. HR-only
    athletes get None (execution is power or pace). ``work_done_pct`` is the work reps
    found against ``planned_reps`` (capped at 100).
    """
    splits = list(splits or [])
    if not splits:
        return None
    lo, hi = band_range(zone)
    results = classify_laps(splits, prefs)
    basis = results[0]["basis"] if results else "none"
    if basis not in ("power", "pace"):
        return None
    thr_pace = prefs.get("threshold_pace_seconds_per_km")
    work = [r for r in results if r["ratio"] is not None and r["ratio"] >= lo * WORK_FLOOR]
    if not work:
        return {"basis": basis, "reps_total": 0, "reps_on_target": 0, "execution_pct": 0,
                "work_done_pct": 0, "faster_than_band": False}
    on = fast = 0
    for r in work:
        ratio = r["ratio"]
        if basis == "power":
            ok = lo * (1 - POWER_TOL) <= ratio and (hi is None or ratio <= hi * (1 + POWER_TOL))
            quick = hi is not None and ratio > hi * (1 + POWER_TOL)
        else:
            pace = thr_pace / ratio
            slow_edge = thr_pace / lo + PACE_TOL_S_KM
            fast_edge = (thr_pace / hi - PACE_TOL_S_KM) if hi is not None else None
            ok = pace <= slow_edge and (fast_edge is None or pace >= fast_edge)
            quick = fast_edge is not None and pace < fast_edge
        on += ok
        fast += quick
    n = len(work)
    done = 100 if not planned_reps else min(100, round(100 * n / planned_reps))
    return {"basis": basis, "reps_total": n, "reps_on_target": on,
            "execution_pct": round(100 * on / n), "work_done_pct": done,
            "faster_than_band": fast * 2 > n}


def _prefs_dict(prefs_row) -> dict:
    g = lambda k: getattr(prefs_row, k, None) if prefs_row is not None else None  # noqa: E731
    return {"ftp_w": g("ftp_w"), "threshold_hr": g("threshold_hr"),
            "threshold_pace_seconds_per_km": g("threshold_pace_seconds_per_km")}


def compute_execution(session, workout, planned) -> Optional[dict[str, Any]]:
    """Execution for a done workout linked to a planned quality session (3 queries, no loop)."""
    from backend.models import UserPreferences, WorkoutSplit

    v2 = getattr(planned, "session_v2", None) or {}
    step = slot_catalog.get_step(v2.get("ladder_step") or "")
    if step is None:
        return None
    splits = (session.query(WorkoutSplit).filter(WorkoutSplit.workout_id == workout.id)
              .order_by(WorkoutSplit.split_index).all())
    prefs = session.query(UserPreferences).filter(UserPreferences.user_id == workout.user_id).first()
    out = execution_score(splits, _prefs_dict(prefs), step["zone"], step["reps"])
    if out is not None:
        out["step"] = step["id"]
        out["slot"] = step["slot"]
    return out


def ensure_execution(session, workout, planned) -> Optional[dict[str, Any]]:
    """Stored execution, computing and storing it once when missing."""
    if workout is None:
        return None
    if workout.execution is not None:
        return workout.execution
    if planned is None:
        return None
    out = compute_execution(session, workout, planned)
    if out is not None:
        workout.execution = out
        session.commit()
    return out
