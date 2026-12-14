"""Race roles, targets, add-on runs and role results (revamp P6-4)."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Optional

from backend.services.checkpoint_detector import is_run_workout

ROLES = ("a_race", "pb", "long_run", "fun")
RECALIBRATING_ROLES = frozenset({"a_race", "pb"})
ADDON_WINDOW_MINUTES = 60
ADDON_DISTANCE_TOLERANCE_KM = 0.5
LINK_DISTANCE_TOLERANCE = 0.15  # #2185: run within 15% of the race distance
POWER_CAP_TOLERANCE = 1.03
PB_LIMIT_PER_BLOCK = 2

ROLE_LABELS = {"a_race": "A race", "pb": "PB attempt", "long_run": "Long run", "fun": "Fun run"}
ROLE_TARGETS = {
    "a_race": "the goal time — this result recalibrates the projection",
    "pb": "a personal best — this result recalibrates the projection",
    "long_run": "a steady effort under the power cap",
    "fun": "enjoy it — this does not recalibrate the projection",
}


def race_role(race) -> str:
    """P6-4 ``races.role`` is the source. Missing/unknown does not recalibrate."""
    role: Optional[str] = getattr(race, "role", None)
    if role in ROLES:
        return role
    return "fun"


def recalibrates(race) -> bool:
    return race_role(race) in RECALIBRATING_ROLES


def _fmt_clock(seconds: int) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def role_target_summary(race) -> str:
    """One-line target. The UI already labels the column Target — no prefix."""
    role = race_role(race)
    goal = getattr(race, "goal_time_seconds", None)
    km = getattr(race, "distance_km", None)
    if role == "a_race" and goal:
        pace = None
        if km:
            from backend.models import compute_goal_pace
            pace, _ = compute_goal_pace(int(goal), float(km))
        if pace:
            return f"{_fmt_clock(int(goal))} · {_fmt_clock(int(pace))} /km"
        return _fmt_clock(int(goal))
    if role == "pb" and goal:
        return _fmt_clock(int(goal))
    if role == "long_run":
        cap = getattr(race, "power_cap_w", None)
        if cap:
            return f"Steady, under {int(cap)} W"
        return "Steady"
    lo = getattr(race, "goal_band_low_seconds", None)
    hi = getattr(race, "goal_band_high_seconds", None)
    if role == "a_race" and lo and hi:
        return f"{_fmt_clock(int(lo))}–{_fmt_clock(int(hi))}"
    return ROLE_TARGETS[role]


def _a_race_dates(races) -> list[date]:
    return sorted({r.race_date for r in races if race_role(r) == "a_race"})


def races_in_a_block(races, race_date: date) -> list:
    """Races between consecutive A races: day after previous A through day before next A."""
    a_dates = _a_race_dates(races)
    if not a_dates:
        return []
    prev_a = max((d for d in a_dates if d < race_date), default=None)
    next_a = min((d for d in a_dates if d > race_date), default=None)
    if prev_a is None or next_a is None:
        return []
    start = prev_a + timedelta(days=1)
    end = next_a
    return [r for r in races if start <= r.race_date < end]


def pb_limit_warning(races, race) -> Optional[str]:
    if race_role(race) != "pb":
        return None
    block = races_in_a_block(races, race.race_date)
    pb_races = sorted(
        [r for r in block if race_role(r) == "pb"],
        key=lambda r: (r.race_date, str(getattr(r, "id", ""))),
    )
    rank = next((i + 1 for i, r in enumerate(pb_races) if getattr(r, "id", None) == getattr(race, "id", object())), None)
    if rank is None:
        rank = sum(1 for r in pb_races if r.race_date <= race.race_date)
    if rank > PB_LIMIT_PER_BLOCK:
        return (
            f"Warning: PB #{rank} in this A-race block "
            f"(recommended limit is {PB_LIMIT_PER_BLOCK})."
        )
    return None


def _wval(obj, key):
    return obj.get(key) if isinstance(obj, dict) else getattr(obj, key, None)


def _workout_end(workout) -> Optional[Any]:
    start = _wval(workout, "start_time")
    dur = _wval(workout, "duration_seconds")
    if start is None or dur is None:
        return None
    return start + timedelta(seconds=int(dur))


def find_addon_workout(race, main_workout, workouts) -> Optional[Any]:
    """First synced run starting within 60 min after the race ends, same calendar day."""
    if main_workout is None:
        return None
    race_end = _workout_end(main_workout)
    if race_end is None:
        return None
    window_end = race_end + timedelta(minutes=ADDON_WINDOW_MINUTES)
    main_id = _wval(main_workout, "id")
    best = None
    best_start = None
    for w in workouts:
        if _wval(w, "id") == main_id:
            continue
        if not is_run_workout(_wval(w, "workout_type") or ""):
            continue
        if _wval(w, "workout_date") != race.race_date:
            continue
        start = _wval(w, "start_time")
        if start is None:
            continue
        if start < race_end or start > window_end:
            continue
        if best_start is None or start < best_start:
            best, best_start = w, start
    return best


def try_auto_link_addon(race, main_workout, workouts) -> Optional[Any]:
    """Return the workout to link, or None. Does not mutate the race."""
    if race.addon_workout_id is not None:
        return None
    return find_addon_workout(race, main_workout, workouts)


def _local_day(w) -> Optional[date]:
    """Bangkok calendar date of a workout (start_time wins over workout_date)."""
    st = _wval(w, "start_time")
    if st is not None:
        try:
            from backend.utils.time import to_bangkok

            return to_bangkok(st).date()
        except (ValueError, TypeError, AttributeError):
            pass
    return _wval(w, "workout_date")


def find_race_workout(race, workouts) -> Optional[Any]:
    """#2185 rule: same Bangkok date, kind run, distance within 15% of the race
    distance; several qualify -> the longest. Pure; does not mutate anything."""
    km = getattr(race, "distance_km", None)
    if not km or float(km) <= 0:
        return None
    km = float(km)
    best, best_dist = None, -1.0
    for w in workouts:
        dist = _wval(w, "distance_km")
        if dist is None or float(dist) <= 0:
            continue
        if not is_run_workout(_wval(w, "workout_type") or ""):
            continue
        if _local_day(w) != race.race_date:
            continue
        if abs(float(dist) - km) > km * LINK_DISTANCE_TOLERANCE:
            continue
        if float(dist) > best_dist:
            best, best_dist = w, float(dist)
    return best


def _result_seconds(workout) -> Optional[int]:
    elapsed = _wval(workout, "elapsed_time_seconds")
    if isinstance(elapsed, int) and elapsed > 0:
        return elapsed
    dur = _wval(workout, "duration_seconds")
    return int(dur) if dur else None


def link_race_workout(session, race, workout) -> None:
    """THE owner of the race <-> workout link. ``workout=None`` unlinks.

    Sets ``races.workout_id`` and, when empty, ``actual_time_seconds`` from the
    linked run (Season reads the result from the same link). Caller commits."""
    if workout is None:
        race.workout_id = None
        return
    race.workout_id = _wval(workout, "id")
    if race.actual_time_seconds is None:
        secs = _result_seconds(workout)
        if secs:
            race.actual_time_seconds = secs
    if race.status == "planned" and race.actual_time_seconds is not None and race.race_date <= (_local_day(workout) or race.race_date):
        race.status = "done"


def auto_link_races(session, user_id, dates=None) -> list[tuple[Any, Any]]:
    """Link every unlinked race (optionally only on ``dates``) to its run.

    Two queries total (races, then runs on those dates). Returns the
    ``(race, workout)`` pairs it linked. Caller commits."""
    from backend.models import Race, Workout

    q = session.query(Race).filter(
        Race.user_id == user_id, Race.race_type == "race", Race.workout_id.is_(None)
    )
    if dates is not None:
        q = q.filter(Race.race_date.in_(list(dates)))
    races = [r for r in q.all() if getattr(r, "race_date", None) is not None]
    if not races:
        return []
    lo = min(r.race_date for r in races) - timedelta(days=1)
    hi = max(r.race_date for r in races) + timedelta(days=1)
    workouts = (
        session.query(Workout)
        .filter(Workout.user_id == user_id, Workout.workout_date >= lo, Workout.workout_date <= hi)
        .all()
    )
    workouts = list(workouts)
    taken = {r.workout_id for r in session.query(Race).filter(Race.user_id == user_id, Race.workout_id.isnot(None)).all()}
    out = []
    for race in sorted(races, key=lambda r: r.race_date):
        pool = [w for w in workouts if w.id not in taken]
        w = find_race_workout(race, pool)
        if w is not None:
            link_race_workout(session, race, w)
            taken.add(w.id)
            out.append((race, w))
    return out


def linked_race_for_workout(session, workout):
    """The race a workout is linked to. One query. The saved link wins; else the
    #2185 rule decides (read-only: persisting is auto_link_races' job after
    sync / create). Returns ``(race | None, inferred)``."""
    from sqlalchemy import or_

    from backend.models import Race

    if workout.workout_date is None:
        return None, False
    races = list(
        session.query(Race)
        .filter(
            Race.user_id == workout.user_id,
            Race.race_type == "race",
            or_(Race.race_date == workout.workout_date, Race.workout_id == workout.id),
        )
        .all()
    )
    for r in races:
        if getattr(r, "workout_id", None) == workout.id:
            return r, False
    best = None
    for r in races:
        if getattr(r, "workout_id", None) is not None:
            continue
        if find_race_workout(r, [workout]) is None:
            continue
        gap = abs(float(r.distance_km) - float(workout.distance_km))
        if best is None or gap < best[0]:
            best = (gap, r)
    return (best[1], True) if best else (None, False)


def review_state(workout, race=None, plan_rpe=None) -> dict[str, Any]:
    """#2185 review rule, the one owner. Reviewed when type AND RPE are set by
    the user, or type is fixed by a race link and the user set the RPE.
    ``reviewed_at`` (the Log pills / Confirm) also counts. An RPE that only
    came from the race plan is *suggested* with a one-tap Confirm."""
    rpe = _wval(workout, "session_effort")
    type_set = bool(_wval(workout, "run_subtype")) or race is not None
    if _wval(workout, "reviewed_at") is not None or (type_set and rpe is not None):
        return {"reviewed": True, "rpe": rpe, "rpe_suggested": False}
    suggested = plan_rpe if plan_rpe is not None else (getattr(race, "planned_rpe", None) if race is not None else None)
    return {
        "reviewed": False,
        "rpe": suggested,
        "rpe_suggested": rpe is None and suggested is not None,
    }


def compute_role_result(
    race,
    main_workout=None,
    addon_workout=None,
) -> Optional[dict[str, Any]]:
    role = race_role(race)
    if role == "fun":
        return None

    actual = race.actual_time_seconds

    if role == "pb":
        goal = race.goal_time_seconds
        if actual is None or goal is None:
            return {"role": role, "status": "unknown"}
        passed = actual <= goal
        return {"role": role, "status": "pass" if passed else "fail", "chip_seconds": actual, "goal_seconds": goal}

    if role == "a_race":
        lo = race.goal_band_low_seconds
        hi = race.goal_band_high_seconds
        if lo is None and hi is None and race.goal_time_seconds is not None:
            lo = hi = int(race.goal_time_seconds)
        if actual is None or lo is None or hi is None:
            return {"role": role, "status": "unknown"}
        if lo <= actual <= hi:
            status = "pass"
        elif actual < lo:
            status = "fast"
        else:
            status = "slow"
        return {
            "role": role,
            "status": status,
            "chip_seconds": actual,
            "band_low_seconds": lo,
            "band_high_seconds": hi,
        }

    if role == "long_run":
        cap = race.power_cap_w
        target_addon = float(race.addon_distance_km) if race.addon_distance_km is not None else 0.0
        if main_workout is None:
            return {"role": role, "status": "unknown"}
        avg_power = _wval(main_workout, "avg_power")
        if cap is None or avg_power is None:
            power_ok = None
        else:
            power_ok = float(avg_power) <= cap * POWER_CAP_TOLERANCE
        addon_km = 0.0
        if addon_workout is not None:
            d = _wval(addon_workout, "distance_km")
            addon_km = float(d) if d is not None else 0.0
        if target_addon <= 0:
            addon_ok = True
        elif addon_workout is None:
            addon_ok = False
        else:
            addon_ok = abs(addon_km - target_addon) <= ADDON_DISTANCE_TOLERANCE_KM
        if power_ok is None:
            return {"role": role, "status": "unknown"}
        passed = bool(power_ok and addon_ok)
        return {
            "role": role,
            "status": "pass" if passed else "fail",
            "avg_power_w": int(avg_power) if avg_power is not None else None,
            "power_cap_w": cap,
            "addon_distance_km": addon_km,
            "addon_target_km": target_addon,
        }

    return None

def race_for_workout(session, workout) -> Optional[dict[str, Any]]:
    """#2186: the race this run is linked to (``races.workout_id``), for the session drawer.

    One owner: the estimate comes from ``race_estimate`` and the result from the linked run, so the
    drawer shows the same numbers as Season, Week and Home. None when the run is not a race run."""
    from backend.models import Race
    from backend.services.race_day_tss import race_estimate

    race = (
        session.query(Race)
        .filter(Race.workout_id == _wval(workout, "id"), Race.user_id == _wval(workout, "user_id"))
        .first()
    )
    if race is None:
        return None
    try:
        est_min = (race_estimate(session, race) or {}).get("duration_minutes")
    except Exception:
        est_min = None
    return {
        "id": str(race.id), "name": race.name, "priority": str(getattr(race, "priority", None) or "C").upper(),
        "estimate_seconds": int(round(float(est_min) * 60)) if est_min else None,
        "result_seconds": int(race.actual_time_seconds) if race.actual_time_seconds is not None else _wval(workout, "duration_seconds"),
    }
