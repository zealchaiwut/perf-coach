"""Aerobic efficiency trend (issue #2295, V-5): owner of the base-block signal.

Qualifying run: a steady Z1-Z2 run of at least 30 minutes, not a race, with no
interval laps (laps classified tempo/threshold/hard by ``lap_classify``).
Split by treadmill (``flat_equivalent_pace`` set) vs outdoor.

Per run:  efficiency factor = avg power / avg HR (speed m/s / HR without power);
          HR at the reference easy pace/power from the run's steady laps.
Per week: median of the qualifying runs.
Long runs: drift comes from ``aerobic_decoupling.compute_decoupling`` (not
recomputed; ``workouts.decoupling_percent`` is the stored output of that owner).
"""
from __future__ import annotations

import statistics
import uuid
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Optional

from backend.services.axis_durability import easy_fraction
from backend.services.lap_classify import BAND_EASY, BAND_STEADY, classify_laps

MIN_DURATION_SECONDS = 30 * 60
MIN_EASY_FRACTION = 0.80
REFERENCE_WEEKS = 8
REFERENCE_TOLERANCE = 0.05
LONG_RUN_SECONDS = 90 * 60
_EXCLUDED_SUBTYPES = frozenset({"race", "interval", "intervals", "tempo", "threshold", "fartlek", "repeats", "hills", "strides"})
_INTERVAL_BANDS = frozenset({"tempo", "threshold", "hard"})
EF_OUTLIER_LOW = 0.5
EF_OUTLIER_HIGH = 2.0
EF_OUTLIER_MIN_POINTS = 3


def _g(o: Any, k: str):
    return o.get(k) if isinstance(o, dict) else getattr(o, k, None)


def is_treadmill(run: Any) -> bool:
    return _g(run, "flat_equivalent_pace") is not None


def has_interval_laps(splits: list, prefs: dict) -> bool:
    """True when any lap is tempo or harder. Without thresholds no lap can be
    banded, so fall back to a pace-spread check (fast lap >12% quicker than median)."""
    if not splits:
        return False
    if any(prefs.get(k) is not None for k in ("ftp_w", "threshold_pace_seconds_per_km", "threshold_hr")):
        return any(c.get("band") in _INTERVAL_BANDS for c in classify_laps(splits, prefs))
    paces = [float(_g(s, "duration_seconds")) / float(_g(s, "distance_km"))
             for s in splits if _g(s, "duration_seconds") and _g(s, "distance_km")]
    if len(paces) < 2:
        return False
    return min(paces) < 0.88 * statistics.median(paces)


def is_qualifying_run(run: Any, splits: Optional[list] = None, prefs: Optional[dict] = None) -> bool:
    if (str(_g(run, "workout_type") or "")).lower() != "run":
        return False
    if (str(_g(run, "run_subtype") or "")).lower() in _EXCLUDED_SUBTYPES:
        return False
    dur = _g(run, "duration_seconds")
    if not dur or int(dur) < MIN_DURATION_SECONDS:
        return False
    if not _g(run, "avg_hr"):
        return False
    frac = easy_fraction(run)
    if frac is None or frac < MIN_EASY_FRACTION:
        return False
    return not has_interval_laps(splits or [], prefs or {})


def efficiency_factor(run: Any) -> Optional[float]:
    hr = _g(run, "avg_hr")
    if not hr:
        return None
    power = _g(run, "avg_power")
    if power:
        return round(float(power) / float(hr), 3)
    km, dur = _g(run, "distance_km"), _g(run, "duration_seconds")
    if km and dur:
        return round((float(km) * 1000.0 / float(dur)) / float(hr) * 100.0, 3)
    return None


def _pace(s: Any) -> Optional[float]:
    d, km = _g(s, "duration_seconds"), _g(s, "distance_km")
    return float(d) / float(km) if d and km and float(km) > 0 else None


def hr_at_reference(splits: list, ref_pace: Optional[float], ref_power: Optional[float]) -> Optional[float]:
    """Duration-weighted HR over steady laps within 5% of the reference."""
    num = den = 0.0
    for s in splits:
        hr, dur = _g(s, "avg_hr"), _g(s, "duration_seconds")
        if not hr or not dur:
            continue
        if ref_power and _g(s, "avg_power"):
            ok = abs(float(_g(s, "avg_power")) - ref_power) <= REFERENCE_TOLERANCE * ref_power
        elif ref_pace and _pace(s):
            ok = abs(_pace(s) - ref_pace) <= REFERENCE_TOLERANCE * ref_pace
        else:
            ok = False
        if ok:
            num += float(hr) * float(dur)
            den += float(dur)
    return round(num / den, 1) if den else None


def derive_reference(runs: list, splits_by_wk: dict) -> tuple[Optional[float], Optional[float]]:
    """(median easy pace s/km, median easy power W) over the given runs' laps."""
    paces, powers = [], []
    for r in runs:
        for s in splits_by_wk.get(_g(r, "id"), []):
            if _g(s, "avg_power"):
                powers.append(float(_g(s, "avg_power")))
            p = _pace(s)
            if p:
                paces.append(p)
    return (statistics.median(paces) if paces else None,
            statistics.median(powers) if powers else None)


def _week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def mark_ef_outliers(series: dict) -> dict:
    """Flag weekly efficiency-factor points outside 0.5x-2x the user's median in range.

    Owner of the outlier rule (#2374). Mutates and returns ``series``: each point
    gets ``ef_outlier`` (bool) and, when flagged, ``ef_note``. A likely cause is
    named only when the week's own power or HR is itself outside the same band
    against the user's median; otherwise the note says only that it is far from
    the user's usual. With fewer than EF_OUTLIER_MIN_POINTS points nothing is
    flagged (the median is not meaningful).
    """
    pts = [p for env in ("treadmill", "outdoor") for p in series.get(env, [])]
    for p in pts:
        p["ef_outlier"] = False
    efs = [p["efficiency_factor"] for p in pts if p.get("efficiency_factor") is not None]
    if len(efs) < EF_OUTLIER_MIN_POINTS:
        return series
    med = statistics.median(efs)
    if med <= 0:
        return series
    med_pw = statistics.median([p["_power"] for p in pts if p.get("_power")] or [0]) or None
    med_hr = statistics.median([p["_hr"] for p in pts if p.get("_hr")] or [0]) or None
    for p in pts:
        ef = p.get("efficiency_factor")
        if ef is None or EF_OUTLIER_LOW * med <= ef <= EF_OUTLIER_HIGH * med:
            continue
        p["ef_outlier"] = True
        note = "Efficiency factor %.2f is %.1fx your median of %.2f in this range; left out of the line." % (ef, ef / med, med)
        cause = None
        pw, hr = p.get("_power"), p.get("_hr")
        if pw and med_pw and not (EF_OUTLIER_LOW * med_pw <= pw <= EF_OUTLIER_HIGH * med_pw):
            cause = "average power %d W is far from your usual %d W" % (round(pw), round(med_pw))
        elif hr and med_hr and not (EF_OUTLIER_LOW * med_hr <= hr <= EF_OUTLIER_HIGH * med_hr):
            cause = "average heart rate %d bpm is far from your usual %d bpm" % (round(hr), round(med_hr))
        if cause:
            note += " Likely cause: " + cause + "."
        p["ef_note"] = note
    for p in pts:
        p.pop("_power", None)
        p.pop("_hr", None)
    return series


def compute_series(runs: list, splits_by_wk: dict, prefs: dict, ref_pace, ref_power,
                   from_d: date, to_d: date) -> dict:
    """Pure core: weekly medians per environment, plus long-run drift points."""
    buckets: dict[str, dict[date, list]] = {"treadmill": defaultdict(list), "outdoor": defaultdict(list)}
    drift = []
    for r in runs:
        wd = _g(r, "workout_date")
        if not (from_d <= wd <= to_d):
            continue
        splits = splits_by_wk.get(_g(r, "id"), [])
        if not is_qualifying_run(r, splits, prefs):
            continue
        env = "treadmill" if is_treadmill(r) else "outdoor"
        buckets[env][_week_start(wd)].append({
            "ef": efficiency_factor(r),
            "power": _g(r, "avg_power"),
            "avg_hr": _g(r, "avg_hr"),
            "hr": hr_at_reference(splits, ref_pace, ref_power),
        })
        if int(_g(r, "duration_seconds")) >= LONG_RUN_SECONDS and _g(r, "decoupling_percent") is not None:
            drift.append({"date": wd.isoformat(), "decoupling_percent": round(float(_g(r, "decoupling_percent")), 1), "environment": env})
    out = {}
    for env, weeks in buckets.items():
        pts = []
        for wk in sorted(weeks):
            rows = weeks[wk]
            efs = [x["ef"] for x in rows if x["ef"] is not None]
            hrs = [x["hr"] for x in rows if x["hr"] is not None]
            pws = [float(x["power"]) for x in rows if x.get("power")]
            ahs = [float(x["avg_hr"]) for x in rows if x.get("avg_hr")]
            pts.append({
                "_power": statistics.median(pws) if pws else None,
                "_hr": statistics.median(ahs) if ahs else None,
                "week_start": wk.isoformat(), "runs": len(rows),
                "efficiency_factor": round(statistics.median(efs), 3) if efs else None,
                "hr_at_reference": round(statistics.median(hrs), 1) if hrs else None,
            })
        out[env] = pts
    drift.sort(key=lambda p: p["date"])
    return mark_ef_outliers({"treadmill": out["treadmill"], "outdoor": out["outdoor"], "long_run_drift": drift})


def aerobic_efficiency(session, user_id: uuid.UUID, from_d: date, to_d: date) -> dict[str, Any]:
    """DB caller: two queries for workouts+splits (none inside loops)."""
    from backend.models import UserPreferences, Workout, WorkoutSplit

    ref_from = from_d - timedelta(weeks=REFERENCE_WEEKS)
    runs = (session.query(Workout)
            .filter(Workout.user_id == user_id, Workout.workout_type.ilike("run"),
                    Workout.workout_date >= min(ref_from, from_d), Workout.workout_date <= to_d)
            .order_by(Workout.workout_date).all())
    ids = [r.id for r in runs]
    splits_by_wk: dict = defaultdict(list)
    if ids:
        for s in (session.query(WorkoutSplit).filter(WorkoutSplit.workout_id.in_(ids))
                  .order_by(WorkoutSplit.workout_id, WorkoutSplit.split_index).all()):
            splits_by_wk[s.workout_id].append(s)
    p = session.query(UserPreferences).filter(UserPreferences.user_id == user_id).first()
    prefs = {
        "ftp_w": getattr(p, "ftp_w", None),
        "threshold_hr": getattr(p, "threshold_hr", None),
        "threshold_pace_seconds_per_km": getattr(p, "threshold_pace_seconds_per_km", None),
    }
    ref_pace = getattr(p, "easy_reference_pace_s_per_km", None)
    ref_power = getattr(p, "easy_reference_power_w", None)
    source = "settings" if (ref_pace or ref_power) else "median_8w"
    if not (ref_pace or ref_power):
        recent_from = to_d - timedelta(weeks=REFERENCE_WEEKS)
        easy = [r for r in runs if r.workout_date >= recent_from
                and is_qualifying_run(r, splits_by_wk.get(r.id, []), prefs)]
        ref_pace, ref_power = derive_reference(easy, splits_by_wk)
        if ref_power:
            ref_pace = None  # power wins when the user has it
    res = compute_series(runs, splits_by_wk, prefs, ref_pace, ref_power, from_d, to_d)
    res["reference"] = {
        "pace_s_per_km": round(ref_pace, 1) if ref_pace else None,
        "power_w": round(ref_power, 1) if ref_power else None,
        "source": source,
    }
    return res


TILE_WEEKS = 4


def _fmt_pace(sec: float) -> str:
    s = int(round(sec))
    return f"{s // 60}:{s % 60:02d}/km"


def aerobic_tile(session, user_id: uuid.UUID, week_start: date) -> Optional[dict[str, Any]]:
    """Home base-week tile payload: HR at the reference over the last TILE_WEEKS weeks.

    Returns None when there is no HR-at-reference point at all. ``first``/``last`` are the
    first and last weekly medians of the series with the most points (outdoor wins ties).
    """
    to_d = week_start + timedelta(days=6)
    from_d = week_start - timedelta(weeks=TILE_WEEKS - 1)
    res = aerobic_efficiency(session, user_id, from_d, to_d)
    best: list = []
    kind = None
    for k in ("outdoor", "treadmill"):
        pts = [p for p in res.get(k, []) if p.get("hr_at_reference") is not None]
        if len(pts) > len(best):
            best, kind = pts, k
    if not best:
        return None
    ref = res.get("reference") or {}
    if ref.get("power_w"):
        ref_label = f"{round(ref['power_w'])} W"
    elif ref.get("pace_s_per_km"):
        ref_label = _fmt_pace(ref["pace_s_per_km"])
    else:
        ref_label = None
    first, last = best[0]["hr_at_reference"], best[-1]["hr_at_reference"]
    return {
        "surface": kind,
        "reference": ref_label,
        "first_bpm": round(first),
        "last_bpm": round(last),
        "weeks": len(best),
        "delta_bpm": round(last - first),
    }
