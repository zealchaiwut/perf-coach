"""Goal ladder (#2299): a marathon / custom / Boston-qualifier goal with steps from today's estimate.

Owners (never re-derived here): race estimate ``race_finish_estimate.estimate_race_finish``; race
equivalence ``riegel.riegel_project`` / ``riegel_half_equivalent``; CTL ``TrainingLoadSnapshot``;
weight ``WeightEntry`` / ``WeightTarget``. Boston standards live in ``backend/data/boston_standards.json``.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Optional

from backend.services.riegel import riegel_half_equivalent, riegel_project

MARATHON_KM = 42.195
STEP_SEC = 15 * 60
LONGEST_RUN_CAP_KM = 32.0
LONGEST_RUN_SHARE = 0.75
MP_WORK_FIRST_KM = 10.0
MP_WORK_LAST_KM = 20.0
CTL_BAND = 0.10
MP_PACE_TOLERANCE = 0.03
LOOKBACK_DAYS = 84
OVERRIDE_KEY = "boston_standards_override"
CATEGORIES = ("men", "women", "nonbinary")
_DATA = Path(__file__).resolve().parent.parent / "data" / "boston_standards.json"


class BQUnavailable(ValueError):
    """Boston qualifier needs birth_date and category."""


def load_standards(session=None) -> dict:
    """The bundled table, replaced by an admin override from app_config when one is saved."""
    if session is not None:
        from backend.models import AppConfig

        row = session.get(AppConfig, OVERRIDE_KEY)
        if row is not None:
            try:
                data = json.loads(row.value)
                if data.get("age_groups"):
                    return data
            except (ValueError, TypeError):
                pass
    return json.loads(_DATA.read_text())


def boston_race_day(year: int) -> date:
    """Patriots' Day: the third Monday of April."""
    d = date(year, 4, 1)
    d += timedelta(days=(7 - d.weekday()) % 7)
    return d + timedelta(days=14)


def age_on(birth: date, on: date) -> int:
    return on.year - birth.year - ((on.month, on.day) < (birth.month, birth.day))


def default_margin(standards: dict, year: int) -> int:
    m = standards.get("cutoff_margin_sec", {})
    return int(m.get(str(year), standards.get("default_cutoff_margin_sec", 0)))


def bq_target(*, birth_date: Optional[date], category: Optional[str], year: int,
              margin_sec: Optional[int] = None, standards: Optional[dict] = None) -> dict:
    """Marathon target = standard for (age on Boston race day, category) minus the cutoff margin."""
    if birth_date is None or category not in CATEGORIES:
        raise BQUnavailable("Add your birth date and category in Settings to use a Boston qualifier goal.")
    st = standards or load_standards()
    race_day = boston_race_day(year)
    age = age_on(birth_date, race_day)
    grp = next((g for g in st["age_groups"] if g["min"] <= age <= g["max"]), None)
    if grp is None:
        raise BQUnavailable(f"No standard for age {age}.")
    standard = int(grp["men_sec"]) + int(st["categories"][category])
    margin = default_margin(st, year) if margin_sec is None else int(margin_sec)
    return {"standard_sec": standard, "margin_sec": margin, "target_sec": standard - margin, "age": age,
            "age_group": grp["label"], "category": category, "race_day": race_day.isoformat(),
            "edition": st.get("edition"), "source": st.get("source")}


def build_steps(est_sec: int, goal_sec: int, step_sec: int = STEP_SEC) -> list[int]:
    """Marathon-time steps from the estimate down to the goal, about step_sec apart, last = goal."""
    if est_sec <= goal_sec:
        return [int(goal_sec)]
    n = max(1, round((est_sec - goal_sec) / step_sec))
    gap = (est_sec - goal_sec) / n
    steps = [int(round((goal_sec + gap * (n - i)) / 60.0) * 60) for i in range(1, n)]
    return steps + [int(goal_sec)]


def step_checkpoints(target_sec: int, *, est_sec: int, ref_ctl: Optional[float], index: int, count: int,
                     distance_km: float = MARATHON_KM, weight_goal_kg: Optional[float] = None) -> dict:
    """Required checkpoints for one step; target_sec is the marathon-equivalent time."""
    out: dict[str, Any] = {
        "half_equiv_sec": riegel_half_equivalent(target_sec, MARATHON_KM),
        "longest_run_km": round(min(LONGEST_RUN_CAP_KM, LONGEST_RUN_SHARE * distance_km), 1),
        "mp_work_km": round(MP_WORK_FIRST_KM + (MP_WORK_LAST_KM - MP_WORK_FIRST_KM) * ((index + 1) / max(count, 1)), 1),
        "mp_pace_sec_per_km": round(target_sec / MARATHON_KM),
    }
    if ref_ctl and est_sec and target_sec:
        lo = ref_ctl * est_sec / target_sec  # fitness scales with the speed ratio of the user's own estimate
        out["ctl_min"], out["ctl_max"] = round(lo), round(lo * (1 + CTL_BAND))
    else:
        out["ctl_min"] = out["ctl_max"] = None
    out["goal_weight_kg"] = weight_goal_kg
    return out


def checkpoint_status(cp: dict, live: dict) -> list[dict]:
    """Live pass/fail per checkpoint from the user's own numbers."""
    rows = []

    def add(key, label, need, have, ok):
        rows.append({"key": key, "label": label, "need": need, "have": have, "met": bool(ok) if have is not None else False})

    he = live.get("half_equiv_sec")
    add("half", "Half-marathon equivalent", cp["half_equiv_sec"], he, he is not None and he <= cp["half_equiv_sec"])
    c = live.get("ctl")
    add("ctl", "CTL", cp["ctl_min"], c, c is not None and cp["ctl_min"] is not None and c >= cp["ctl_min"])
    lr = live.get("longest_run_km")
    add("longest", "Longest run (km)", cp["longest_run_km"], lr, lr is not None and lr >= cp["longest_run_km"])
    mp = live.get("mp_km")
    add("mp", "Marathon-pace work (km)", cp["mp_work_km"], mp, mp is not None and mp >= cp["mp_work_km"])
    if cp.get("goal_weight_kg") is not None:
        w = live.get("weight_kg")
        add("weight", "Goal weight (kg)", cp["goal_weight_kg"], w, w is not None and w <= cp["goal_weight_kg"])
    return rows


def _live_numbers(session, user_id, today: date, est_marathon_sec, mp_pace) -> dict:
    from sqlalchemy import func

    from backend.models import TrainingLoadSnapshot, WeightEntry, Workout, WorkoutSplit

    since = today - timedelta(days=LOOKBACK_DAYS)
    snap = (session.query(TrainingLoadSnapshot.ctl)
            .filter(TrainingLoadSnapshot.user_id == user_id, TrainingLoadSnapshot.snapshot_date <= today)
            .order_by(TrainingLoadSnapshot.snapshot_date.desc()).first())
    longest = (session.query(func.max(Workout.distance_km))
               .filter(Workout.user_id == user_id, Workout.workout_date >= since, Workout.workout_date <= today,
                       Workout.workout_type.ilike("%run%")).scalar())
    w = (session.query(WeightEntry.weight_kg).filter(WeightEntry.user_id == user_id, WeightEntry.entry_date <= today)
         .order_by(WeightEntry.entry_date.desc()).first())
    return {
        "ctl": float(snap[0]) if snap else None,
        "longest_run_km": float(longest) if longest else None,
        "weight_kg": float(w[0]) if w else None,
        "half_equiv_sec": riegel_half_equivalent(est_marathon_sec, MARATHON_KM) if est_marathon_sec else None,
        "mp_rows": _mp_rows(session, user_id, since, today),
    }


def _mp_rows(session, user_id, since: date, today: date) -> list[tuple[float, float]]:
    """(km, sec/km) of run splits in the window; one query, filtered per step in Python."""
    from backend.models import Workout, WorkoutSplit

    rows = (session.query(WorkoutSplit.distance_km, WorkoutSplit.duration_seconds)
            .join(Workout, Workout.id == WorkoutSplit.workout_id)
            .filter(Workout.user_id == user_id, Workout.workout_date >= since, Workout.workout_date <= today,
                    Workout.workout_type.ilike("%run%"), WorkoutSplit.distance_km > 0).all())
    return [(float(d), float(s) / float(d)) for d, s in rows]


def mp_km(rows: list[tuple[float, float]], pace: float) -> float:
    lo, hi = pace * (1 - MP_PACE_TOLERANCE), pace * (1 + MP_PACE_TOLERANCE)
    return round(sum(d for d, p in rows if lo <= p <= hi), 1)


def get_goal(session, user_id):
    from backend.models import GoalLadder

    return session.query(GoalLadder).filter(GoalLadder.user_id == user_id).first()


def resolve_goal(session, user, g) -> dict:
    """{distance_km, target_sec, bq?} for a stored goal row; BQ is recomputed from the profile."""
    if g.goal_type == "bq":
        bq = bq_target(birth_date=user.birth_date, category=getattr(user, "athlete_category", None),
                       year=g.target_year, margin_sec=g.cutoff_margin_sec, standards=load_standards(session))
        return {"distance_km": MARATHON_KM, "target_sec": bq["target_sec"], "bq": bq}
    dist = float(g.distance_km) if g.goal_type == "custom" and g.distance_km else MARATHON_KM
    return {"distance_km": dist, "target_sec": int(g.target_seconds), "bq": None}


def _current_marathon_estimate(session, user_id, today: date) -> tuple[Optional[int], Optional[Any]]:
    from backend.services.perf_a_race import next_a_race
    from backend.services.race_finish_estimate import estimate_race_finish

    race = next_a_race(session, user_id, today)
    if race is None or not race.distance_km:
        return None, race
    est = estimate_race_finish(user_id, race, today, db=session)
    sec = est.get("est_sec")
    if not sec or est.get("unavailable"):
        return None, race
    return riegel_project(sec, float(race.distance_km), MARATHON_KM), race


def ladder_payload(session, user, today: date) -> dict:
    g = get_goal(session, user.id)
    if g is None:
        return {"goal": None, "bq_available": bool(user.birth_date and getattr(user, "athlete_category", None) in CATEGORIES)}
    from backend.models import Race, WeightTarget

    try:
        res = resolve_goal(session, user, g)
    except BQUnavailable as e:
        return {"goal": {"type": g.goal_type}, "error": str(e), "bq_available": False}
    dist, target = res["distance_km"], res["target_sec"]
    goal_marathon = riegel_project(target, dist, MARATHON_KM)
    est, _race = _current_marathon_estimate(session, user.id, today)
    steps = list(g.steps) if g.steps else [{"target_sec": t} for t in build_steps(est or goal_marathon, goal_marathon, g.step_seconds or STEP_SEC)]
    race_ids = [s.get("race_id") for s in steps if s.get("race_id")]
    races = {str(r.id): r for r in session.query(Race).filter(Race.id.in_(race_ids)).all()} if race_ids else {}
    wt = (session.query(WeightTarget).filter(WeightTarget.user_id == user.id, WeightTarget.status == "active").first())
    weight_goal = float(wt.target_weight_kg) if wt is not None else None
    live = _live_numbers(session, user.id, today, est, None)
    rows = live.pop("mp_rows")
    out_steps, current_idx = [], None
    for i, s in enumerate(steps):
        t = int(s["target_sec"])
        cp = step_checkpoints(t, est_sec=est or goal_marathon, ref_ctl=live["ctl"] if est else None, index=i, count=len(steps),
                              distance_km=dist, weight_goal_kg=weight_goal if i == len(steps) - 1 else None)
        status = checkpoint_status(cp, {**live, "mp_km": mp_km(rows, t / MARATHON_KM)})
        done = bool(est) and est <= t
        if not done and current_idx is None:
            current_idx = i
        r = races.get(str(s.get("race_id")))
        out_steps.append({"target_sec": t, "date": s.get("date"), "race_id": s.get("race_id"),
                          "race_name": r.name if r else None, "checkpoints": cp, "status": status,
                          "met": sum(1 for x in status if x["met"]), "of": len(status), "state": "done" if done else "future"})
    if current_idx is not None:
        out_steps[current_idx]["state"] = "current"
    return {"goal": {"type": g.goal_type, "distance_km": dist, "target_sec": target, "target_year": g.target_year,
                     "marathon_target_sec": goal_marathon, "bq": res["bq"], "step_seconds": g.step_seconds or STEP_SEC},
            "estimate_marathon_sec": est, "steps": out_steps, "current_index": current_idx, "bq_available": True}


def home_line(payload: dict) -> Optional[dict]:
    """One-line Home card: next step, its race and checkpoint count."""
    i = payload.get("current_index")
    if not payload.get("goal") or i is None:
        return None
    s = payload["steps"][i]
    t = s["target_sec"]
    # "sub-4:00" label: the next whole minute above the target time.
    mins = -(-int(t) // 60)
    label = "sub-%d:%02d" % (mins // 60, mins % 60)
    return {"target_sec": t, "label": label, "race_name": s.get("race_name"), "met": s["met"], "of": s["of"]}


def today_year(today: date) -> int:
    """Default BQ year: next Boston race day still ahead (this year until Patriots' Day, then next year)."""
    return today.year if today <= boston_race_day(today.year) else today.year + 1
