"""Helpers for merging workout data from multiple sources (manual, Strava, Stryd)."""
from datetime import timedelta
import uuid as _uuid

from sqlalchemy.orm import Session as _Session

# workouts enforces ck_workouts_avg_hr_range / ck_workouts_max_hr_range: HR must
# be NULL or within [20, 250]. Strava can report sentinel/garbage heart rate
# (-1, 0, single digits); writing those crashes reconcile on the check
# constraint, which rolls back the whole sync (so the Strava link + activity
# streams never persist). Nullify out-of-range HR so a bogus source value is
# ignored — letting a valid source (e.g. Stryd) win the merge instead.
HR_MIN = 20
HR_MAX = 250
# A workout AVERAGE below this is not believable (a 37 is a strap dropout, not a
# run). Single samples and resting HR keep the wide HR_MIN limit. The raw value
# stays stored; readers clean it with clean_avg_hr so it shows as a dash and is
# left out of drift, efficiency and TSS by heart rate.
AVG_HR_MIN = 60


def clean_hr(value):
    """Return an int HR within [HR_MIN, HR_MAX], else None."""
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if HR_MIN <= v <= HR_MAX:
        return int(round(v))
    return None


def clean_avg_hr(value):
    """Workout-average HR within [AVG_HR_MIN, HR_MAX] as int, else None."""
    hr = clean_hr(value)
    return hr if hr is not None and hr >= AVG_HR_MIN else None


def compute_best_values(workout) -> dict:
    """Return best field values across manual_overrides → Strava → Stryd → legacy workout.

    Works with any object that has the expected attributes (ORM instance or SimpleNamespace).
    """
    from backend.services import source_registry as _sr

    overrides = workout.manual_overrides or {}
    # Source rows in registry merge order (strava, stryd, garmin, ...); a source
    # without a linked activity row is skipped.
    rows = [
        (k, getattr(workout, f"{k}_activity", None)) for k in _sr.synced_keys()
    ]
    rows = [(k, r) for k, r in rows if r is not None]

    def _pick(key, workout_attr, only=None):
        if key in overrides and overrides[key] is not None:
            return overrides[key]
        for src_key, row in rows:
            attr = (only or {}).get(src_key, key if only is None else None)
            val = getattr(row, attr, None) if attr else None
            if val is not None:
                return val
        return getattr(workout, workout_attr, None) if workout_attr else None

    def _pick_avg_hr():
        # Sanitize each candidate BEFORE applying source precedence, so a bogus
        # Strava value (e.g. -1) is skipped and a valid Stryd HR wins instead.
        if "avg_hr" in overrides:
            ov = clean_hr(overrides["avg_hr"])
            if ov is not None:
                return ov
        for src in [r for _, r in rows] + [workout]:
            hr = clean_hr(getattr(src, "avg_hr", None)) if src is not None else None
            if hr is not None:
                return hr
        return None

    return {
        "best_distance_km": _pick("distance_km", "distance_km"),
        "best_duration_seconds": _pick("duration_seconds", "duration_seconds"),
        "best_avg_hr": _pick_avg_hr(),
        "best_avg_power_w": _pick("avg_power_w", None),
        "best_tss": _pick("tss", "tss", only={"stryd": "tss"}),
        "best_name": _pick("name", "name"),
    }


def find_matching_workout(start_time, user_id, tolerance_minutes: int = 5, *, session=None):
    """Return the Workout whose start_time is closest to start_time within ±tolerance_minutes.

    Returns None if no workout exists within the window.
    Accepts an optional session kwarg for testing; otherwise opens its own.
    """
    from backend.db import engine
    from backend.models import Workout

    uid = user_id if isinstance(user_id, _uuid.UUID) else _uuid.UUID(str(user_id))
    window = timedelta(minutes=tolerance_minutes)
    lower = start_time - window
    upper = start_time + window

    def _query(s):
        return (
            s.query(Workout)
            .filter(
                Workout.user_id == uid,
                Workout.start_time >= lower,
                Workout.start_time <= upper,
            )
            .all()
        )

    if session is not None:
        candidates = _query(session)
    else:
        with _Session(engine) as s:
            candidates = _query(s)

    if not candidates:
        return None
    return min(candidates, key=lambda w: abs((w.start_time - start_time).total_seconds()))
