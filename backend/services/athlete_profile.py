"""Athlete profile owner (S-1): thresholds, zones, goal pace, history, strength, inputs.

One dict, built once per request with a bounded number of queries (no query in a loop)
and cached per user and day through ``home_cache``. Zones use the one band table in
``lap_classify`` (``BANDS`` / ``zone_for``). No LLM, no JS maths.
"""
from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from backend.services import home_cache
from backend.services.lap_classify import BANDS, aggregate_intensity_zones, zone_for  # noqa: F401

CACHE_KEY = "derived:athlete_profile:v1"
QUALITY_SLOTS = ("threshold", "intervals", "race_pace", "long")
PAIN_KEYWORDS = ("calf", "achilles", "shin", "knee", "hip", "back", "pain", "sore", "tight")
_REAL_WORDS = ("pain", "sharp", "hurt", "injur", "limp")
STALE_DAYS = 42  # 6 weeks


def _iso(dt) -> Optional[str]:
    return dt.isoformat() if dt is not None else None


def _threshold(value, source, set_at) -> dict:
    return {"value": value, "source": source, "set_at": _iso(set_at)}


def build_zones(cp_w: Optional[int], pace_s_km: Optional[int]) -> dict:
    """Per band: pace range (threshold pace / ratio) and power range (CP x ratio).

    ``None`` bound = open ended. Pace ``slow`` is the slower (larger s/km) end.
    """
    zones: dict[str, dict] = {}
    for band, lo, hi in BANDS:
        pace = power = None
        if pace_s_km:
            pace = {
                "slow_s_per_km": round(pace_s_km / lo) if lo else None,
                "fast_s_per_km": round(pace_s_km / hi) if hi else None,
            }
        if cp_w:
            power = {
                "min_w": round(cp_w * lo) if lo else None,
                "max_w": round(cp_w * hi) if hi else None,
            }
        zones[band] = {"ratio_min": lo or None, "ratio_max": hi, "pace": pace, "power": power}
    return zones


def pain_flags(texts: list[tuple[str, Optional[str]]]) -> list[dict]:
    """Keyword rules over (origin, text) pairs -> [{area, severity, origin}] (light|real)."""
    flags: dict[str, dict] = {}
    for origin, text in texts:
        low = (text or "").lower()
        for kw in PAIN_KEYWORDS:
            if re.search(rf"\b{kw}", low):
                sev = "real" if any(w in low for w in _REAL_WORDS) else "light"
                cur = flags.get(kw)
                if cur is None or (sev == "real" and cur["severity"] == "light"):
                    flags[kw] = {"area": kw, "severity": sev, "origin": origin}
    return list(flags.values())


def goal_pace_from_race(race) -> Optional[dict]:
    if race is None or not race.goal_time_seconds or not race.distance_km or float(race.distance_km) <= 0:
        return None
    return {
        "race": race.name,
        "race_date": race.race_date.isoformat(),
        "distance_km": float(race.distance_km),
        "goal_time_seconds": int(race.goal_time_seconds),
        "pace_s_per_km": round(race.goal_time_seconds / float(race.distance_km)),
    }


def _load(session, user_id, today: date) -> dict[str, Any]:
    from backend.models import (
        PlannedSession, Race, UserPreferences, WeeklyCheckIn, Workout, WorkoutExercise, WorkoutSplit,
    )

    prefs = session.query(UserPreferences).filter(UserPreferences.user_id == user_id).first()
    g = lambda n: getattr(prefs, n, None) if prefs else None  # noqa: E731
    thresholds = {
        "cp": _threshold(g("ftp_w"), g("ftp_w_source"), g("ftp_w_updated_at")),
        "threshold_pace": _threshold(
            g("threshold_pace_seconds_per_km"),
            g("threshold_pace_seconds_per_km_source"),
            g("threshold_pace_seconds_per_km_updated_at"),
        ),
        "threshold_hr": _threshold(g("threshold_hr"), g("threshold_hr_source"), g("threshold_hr_updated_at")),
        "max_hr": _threshold(g("max_hr"), None, None),
        "zone2_hr": {
            "min": g("zone2_hr_min"), "max": g("zone2_hr_max"),
            "source": None, "set_at": _iso(g("zone2_hr_max_updated_at")),
        },
    }
    zones = build_zones(g("ftp_w"), g("threshold_pace_seconds_per_km"))

    race = (
        session.query(Race)
        .filter(Race.user_id == user_id, Race.priority == "A", Race.race_date >= today,
                Race.status == "planned")
        .order_by(Race.race_date.asc()).first()
    )

    # Runs, last 4 weeks (one query) + their splits (one query).
    since = today - timedelta(days=28)
    runs = (
        session.query(Workout)
        .filter(Workout.user_id == user_id, Workout.workout_type == "run",
                Workout.workout_date >= since, Workout.workout_date <= today)
        .order_by(Workout.workout_date.desc()).all()
    )
    longest = max(runs, key=lambda w: w.duration_seconds or 0, default=None)
    longest_run = None
    if longest is not None and longest.duration_seconds:
        longest_run = {
            "date": longest.workout_date.isoformat(),
            "minutes": round(longest.duration_seconds / 60),
            "km": float(longest.distance_km) if longest.distance_km is not None else None,
        }
    prefs_d = {
        "ftp_w": g("ftp_w"), "threshold_hr": g("threshold_hr"),
        "threshold_pace_seconds_per_km": g("threshold_pace_seconds_per_km"),
    }
    weekly: dict[str, dict] = {}
    by_id = {w.id: w for w in runs}
    if by_id:
        splits = session.query(WorkoutSplit).filter(WorkoutSplit.workout_id.in_(list(by_id))).all()
        grouped: dict[Any, list] = {}
        for sp in splits:
            grouped.setdefault(sp.workout_id, []).append(sp)
        for wid, sps in grouped.items():
            w = by_id[wid]
            wk = (w.workout_date - timedelta(days=w.workout_date.weekday())).isoformat()
            z = aggregate_intensity_zones(sps, prefs_d)
            dur = sum((s.duration_seconds or 0) for s in sps) / 60.0
            acc = weekly.setdefault(wk, {"low_min": 0.0, "moderate_min": 0.0, "high_min": 0.0})
            for k, pk in (("low_min", "low_pct"), ("moderate_min", "moderate_pct"), ("high_min", "high_pct")):
                if z.get(pk) is not None:
                    acc[k] += dur * z[pk] / 100.0
    pace_vs_cp = None
    cp_v, pace_v = g("ftp_w"), g("threshold_pace_seconds_per_km")
    if cp_v and pace_v:
        devs = []
        for w in runs:
            if not (w.avg_power and w.distance_km and w.duration_seconds and float(w.distance_km) > 0):
                continue
            ratio = pace_v / (w.duration_seconds / float(w.distance_km))
            if zone_for(ratio) in ("steady", "tempo", "threshold"):
                devs.append(w.avg_power / (cp_v * ratio) - 1)
        if devs:
            pace_vs_cp = round(sum(devs) / len(devs) * 100, 1)
    weekly_zone_minutes = {k: {m: round(v) for m, v in d.items()} for k, d in sorted(weekly.items())}

    # Quality-slot history: last 3 matched sessions per slot (one query for sessions, one for workouts).
    ps = (
        session.query(PlannedSession)
        .filter(PlannedSession.user_id == user_id, PlannedSession.planned_date < today,
                PlannedSession.planned_date >= today - timedelta(days=120),
                PlannedSession.matched_workout_id.isnot(None))
        .order_by(PlannedSession.planned_date.desc()).limit(120).all()
    )
    wids = [p.matched_workout_id for p in ps]
    wmap = {}
    if wids:
        wmap = {w.id: w for w in session.query(Workout).filter(Workout.id.in_(wids)).all()}
    slots: dict[str, list] = {}
    for p in ps:
        v2 = p.session_v2 if isinstance(p.session_v2, dict) else {}
        slot = v2.get("slot") or p.session_type
        if slot not in QUALITY_SLOTS or len(slots.get(slot, [])) >= 3:
            continue
        w = wmap.get(p.matched_workout_id)
        wv2 = (w.session_v2 if w is not None and isinstance(w.session_v2, dict) else {})
        slots.setdefault(slot, []).append({
            "date": p.planned_date.isoformat(),
            "planned_rpe": v2.get("rpe") or v2.get("planned_rpe"),
            "reviewed_rpe": getattr(w, "session_effort", None),
            "execution": wv2.get("execution"),
        })

    # Strength: last logged set per exercise (one query, same top-set rule as the drawer).
    from backend.services.strength_detail import _load_summary, _norm

    srows = (
        session.query(Workout.workout_date, WorkoutExercise)
        .join(WorkoutExercise, WorkoutExercise.workout_id == Workout.id)
        .filter(Workout.user_id == user_id, Workout.workout_date <= today)
        .order_by(Workout.workout_date.desc()).limit(400).all()
    )
    strength: dict[str, dict] = {}
    for d, e in srows:
        k = _norm(e.name)
        if k in strength:
            continue
        summ = _load_summary(e)
        if summ.get("top_kg") is None and summ.get("top_reps") is None:
            continue
        strength[k] = {"name": e.name, "date": d.isoformat(), "kg": summ["top_kg"],
                       "reps": summ["top_reps"], "rpe": getattr(e, "rpe", None)}

    # Inputs: latest check-in + pain flags from review notes and the check-in note.
    ci = (
        session.query(WeeklyCheckIn).filter(WeeklyCheckIn.user_id == user_id)
        .order_by(WeeklyCheckIn.week_start.desc()).first()
    )
    checkin = None
    if ci is not None:
        checkin = {"week_start": ci.week_start.isoformat(), "feet": ci.feet, "bed_bucket": ci.bed_bucket,
                   "motivation": ci.motivation, "note": ci.note,
                   "completed": ci.completed_at is not None}
    texts = [("review", w.remarks) for w in runs if w.remarks and w.reviewed_at is not None]
    if ci is not None and ci.note:
        texts.append(("check-in", ci.note))

    return {
        "as_of": today.isoformat(),
        "pace_vs_cp_pct": pace_vs_cp,
        "thresholds": thresholds,
        "zones": zones,
        "goal_pace": goal_pace_from_race(race),
        "history": {
            "longest_run_4w": longest_run,
            "quality_slots": slots,
            "weekly_zone_minutes": weekly_zone_minutes,
            "execution": [{"date": w.workout_date.isoformat(), "workout_id": str(w.id), **w.execution}
                          for w in runs if w.execution],  # #2273
        },
        "strength": strength,
        "inputs": {"checkin": checkin, "pain_flags": pain_flags(texts)},
    }


def athlete_profile(session, user_id: uuid.UUID, today: date, *, use_cache: bool = True) -> dict[str, Any]:
    """The profile dict. Cached per user and day (60 s in-process, home_cache patterns)."""
    if not use_cache:
        return _load(session, user_id, today)
    return home_cache.get_or_compute(user_id, f"{CACHE_KEY}:{today.isoformat()}",
                                     lambda: _load(session, user_id, today))


def invalidate_profile(user_id: uuid.UUID) -> None:
    home_cache.invalidate(user_id)


def threshold_warnings(profile: dict, today: Optional[date] = None) -> list[dict]:
    """Consistency warnings for Settings > Thresholds. Never changes anything."""
    t = profile["thresholds"]
    today = today or date.fromisoformat(profile["as_of"])
    out: list[dict] = []
    thr_hr, max_hr = t["threshold_hr"]["value"], t["max_hr"]["value"]
    z2_max = t["zone2_hr"]["max"]
    if z2_max and thr_hr and z2_max / thr_hr >= 0.89:
        lo, hi = round(thr_hr * 0.85), round(thr_hr * 0.89)
        out.append({"code": "zone2_near_threshold",
                    "message": f"Zone 2 HR top ({z2_max}) is about the same as threshold HR ({thr_hr}). "
                               f"Zone 2 usually ends at {lo}–{hi}.",
                    "suggested_zone2_max": hi})
    if thr_hr and max_hr and not (0.86 <= thr_hr / max_hr <= 0.94):
        out.append({"code": "threshold_hr_vs_max",
                    "message": f"Threshold HR is {round(thr_hr / max_hr * 100)}% of max HR ({thr_hr} / {max_hr}). "
                               "The usual range is 86–94%."})
    cp, pace = t["cp"]["value"], t["threshold_pace"]["value"]
    pace_vs_cp = profile.get("pace_vs_cp_pct")
    if pace_vs_cp is not None and abs(pace_vs_cp) > 5:
        out.append({"code": "pace_cp_disagree",
                    "message": f"Threshold pace and CP disagree by {abs(round(pace_vs_cp))}%."})
    for key, label in (("cp", "CP"), ("threshold_pace", "Threshold pace"),
                       ("threshold_hr", "Threshold HR")):
        item = t[key]
        if item["value"] is None:
            continue
        if item["set_at"] is None:
            out.append({"code": f"{key}_no_date", "message": f"{label} has no set date."})
        else:
            at = datetime.fromisoformat(item["set_at"])
            if at.tzinfo is None:
                at = at.replace(tzinfo=timezone.utc)
            if (today - at.date()).days > STALE_DAYS:
                out.append({"code": f"{key}_stale", "message": f"{label} was set over 6 weeks ago."})
    return out
