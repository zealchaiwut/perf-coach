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


def _series(session, user_id, since: date, today: date) -> dict:
    """Dated data from the owners, one query each (no query in a loop), for windowing per step."""
    from backend.models import Race, TrainingLoadSnapshot, WeightEntry, Workout, WorkoutSplit

    ctl = [(d, float(v)) for d, v in session.query(TrainingLoadSnapshot.snapshot_date, TrainingLoadSnapshot.ctl)
           .filter(TrainingLoadSnapshot.user_id == user_id, TrainingLoadSnapshot.snapshot_date >= since,
                   TrainingLoadSnapshot.snapshot_date <= today, TrainingLoadSnapshot.ctl.isnot(None))
           .order_by(TrainingLoadSnapshot.snapshot_date).all()]
    runs = [(d, float(k)) for d, k in session.query(Workout.workout_date, Workout.distance_km)
            .filter(Workout.user_id == user_id, Workout.workout_date >= since, Workout.workout_date <= today,
                    Workout.workout_type.ilike("%run%"), Workout.distance_km.isnot(None))
            .order_by(Workout.workout_date).all()]
    weights = [(d, float(w)) for d, w in session.query(WeightEntry.entry_date, WeightEntry.weight_kg)
               .filter(WeightEntry.user_id == user_id, WeightEntry.entry_date >= since, WeightEntry.entry_date <= today)
               .order_by(WeightEntry.entry_date).all()]
    splits = [(d, float(km), float(sec) / float(km)) for d, km, sec in
              session.query(Workout.workout_date, WorkoutSplit.distance_km, WorkoutSplit.duration_seconds)
              .join(Workout, Workout.id == WorkoutSplit.workout_id)
              .filter(Workout.user_id == user_id, Workout.workout_date >= since, Workout.workout_date <= today,
                      Workout.workout_type.ilike("%run%"), WorkoutSplit.distance_km > 0,
                      WorkoutSplit.duration_seconds.isnot(None))
              .order_by(Workout.workout_date).all()]
    return {"ctl": ctl, "runs": runs, "weights": weights, "splits": splits}


def race_history(session, user_id) -> list[dict]:
    """Every finished race as stored: marathon equivalent (race.marathon_equiv_seconds) and its half equivalent."""
    from backend.models import Race

    out = []
    for r in (session.query(Race).filter(Race.user_id == user_id, Race.actual_time_seconds.isnot(None),
                                         Race.marathon_equiv_seconds.isnot(None)).order_by(Race.race_date).all()):
        m = int(r.marathon_equiv_seconds)
        out.append({"race_id": str(r.id), "name": r.name, "date": r.race_date.isoformat(),
                    "distance_km": float(r.distance_km), "actual_sec": int(r.actual_time_seconds),
                    "marathon_equiv_sec": m, "half_equiv_sec": riegel_half_equivalent(m, MARATHON_KM)})
    return out


def step_window(steps: list[dict], i: int, today: date) -> tuple[date, date]:
    """A step's date window: after the previous dated step, up to its own date (or today when undated)."""
    def _d(x):
        try:
            return date.fromisoformat(str(x)[:10]) if x else None
        except ValueError:
            return None

    end = _d(steps[i].get("date")) or today
    start = None
    for j in range(i - 1, -1, -1):
        pd = _d(steps[j].get("date"))
        if pd:
            start = pd + timedelta(days=1)
            break
    if start is None or start > end:
        start = min(end, today) - timedelta(days=LOOKBACK_DAYS)
    return start, end


def windowed_status(cp: dict, series: dict, history: list[dict], start: date, end: date,
                    est_half: Optional[int], pace: float, today: date) -> list[dict]:
    """checkpoint_status from data inside [start, end] only, each row with the date it was met."""
    def inwin(d):
        return start <= d <= end

    def first(pairs, ok):
        for d, v in pairs:
            if inwin(d) and ok(v):
                return d.isoformat()
        return None

    halves = [(date.fromisoformat(h["date"]), h["half_equiv_sec"]) for h in history]
    in_halves = [v for d, v in halves if inwin(d)]
    ctl = [v for d, v in series["ctl"] if inwin(d)]
    runs = [v for d, v in series["runs"] if inwin(d)]
    wts = [v for d, v in series["weights"] if inwin(d)]
    lo, hi = pace * (1 - MP_PACE_TOLERANCE), pace * (1 + MP_PACE_TOLERANCE)
    mp_rows = [(d, k) for d, k, p in series["splits"] if inwin(d) and lo <= p <= hi]
    half_have = min(in_halves) if in_halves else None
    if est_half is not None and inwin(today) and (half_have is None or est_half < half_have):
        half_have = est_half
    live = {"half_equiv_sec": half_have, "ctl": max(ctl) if ctl else None, "longest_run_km": max(runs) if runs else None,
            "mp_km": round(sum(k for _, k in mp_rows), 1) if mp_rows else None, "weight_kg": min(wts) if wts else None}
    rows = checkpoint_status(cp, live)
    acc, mp_met = 0.0, None
    for d, k in mp_rows:
        acc += k
        if acc >= cp["mp_work_km"]:
            mp_met = d.isoformat()
            break
    half_met = first(halves, lambda v: v <= cp["half_equiv_sec"])
    if half_met is None and rows[0]["met"]:
        half_met = today.isoformat()  # met by today's estimate
    dates = {"half": half_met, "ctl": first(series["ctl"], lambda v: cp["ctl_min"] is not None and v >= cp["ctl_min"]),
             "longest": first(series["runs"], lambda v: v >= cp["longest_run_km"]), "mp": mp_met,
             "weight": first(series["weights"], lambda v: cp.get("goal_weight_kg") is not None and v <= cp["goal_weight_kg"])}
    for r in rows:
        r["met_on"] = dates.get(r["key"]) if r["met"] else None
    return rows


def checkpoint_history(history: list[dict], series: dict) -> dict:
    """Latest reading per training checkpoint, plus every race's half equivalent (oldest first)."""
    def last(pairs):
        return [{"date": pairs[-1][0].isoformat(), "value": round(pairs[-1][1], 1)}] if pairs else []

    longest = max(series["runs"], key=lambda x: x[1], default=None)
    return {"half": [{"date": h["date"], "value": h["half_equiv_sec"], "race_name": h["name"]} for h in history],
            "ctl": last(series["ctl"]), "weight_kg": last(series["weights"]),
            "longest_run_km": [{"date": longest[0].isoformat(), "value": longest[1]}] if longest else []}


def mp_km(rows: list[tuple[float, float]], pace: float) -> float:
    lo, hi = pace * (1 - MP_PACE_TOLERANCE), pace * (1 + MP_PACE_TOLERANCE)
    return round(sum(r[0] for r in rows if lo <= r[1] <= hi), 1)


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
        return {"goal": None, "bq_available": bool(user.birth_date and getattr(user, "athlete_category", None) in CATEGORIES),
                "setup": setup_payload(session, user, today)}
    from backend.models import Race, WeightTarget

    try:
        res = resolve_goal(session, user, g)
    except BQUnavailable as e:
        return {"goal": {"type": g.goal_type}, "error": str(e), "bq_available": False,
                "setup": setup_payload(session, user, today)}
    dist, target = res["distance_km"], res["target_sec"]
    goal_marathon = riegel_project(target, dist, MARATHON_KM)
    est, _race = _current_marathon_estimate(session, user.id, today)
    steps = list(g.steps) if g.steps else [{"target_sec": t} for t in build_steps(est or goal_marathon, goal_marathon, g.step_seconds or STEP_SEC)]
    race_ids = [s.get("race_id") for s in steps if s.get("race_id")]
    races = {str(r.id): r for r in session.query(Race).filter(Race.id.in_(race_ids)).all()} if race_ids else {}
    wt = (session.query(WeightTarget).filter(WeightTarget.user_id == user.id, WeightTarget.status == "active").first())
    weight_goal = float(wt.target_weight_kg) if wt is not None else None
    history = race_history(session, user.id)
    windows = [step_window(steps, i, today) for i in range(len(steps))]
    series = _series(session, user.id, min(w[0] for w in windows), today)
    est_half = riegel_half_equivalent(est, MARATHON_KM) if est else None
    ref_ctl = series["ctl"][-1][1] if series["ctl"] else None
    out_steps, current_idx = [], None
    for i, s in enumerate(steps):
        t = int(s["target_sec"])
        cp = step_checkpoints(t, est_sec=est or goal_marathon, ref_ctl=ref_ctl if est else None, index=i, count=len(steps),
                              distance_km=dist, weight_goal_kg=weight_goal if i == len(steps) - 1 else None)
        start, end = windows[i]
        status = windowed_status(cp, series, history, start, end, est_half, t / MARATHON_KM, today)
        done = bool(est) and est <= t
        if not done and current_idx is None:
            current_idx = i
        r = races.get(str(s.get("race_id")))
        out_steps.append({"target_sec": t, "date": s.get("date"), "race_id": s.get("race_id"),
                          "race_name": r.name if r else None, "checkpoints": cp, "status": status,
                          "window": {"start": start.isoformat(), "end": end.isoformat()},
                          "met": sum(1 for x in status if x["met"]), "of": len(status), "state": "done" if done else "future"})
    if current_idx is not None:
        out_steps[current_idx]["state"] = "current"
    out = {"goal": {"type": g.goal_type, "distance_km": dist, "target_sec": target, "target_year": g.target_year,
                    "marathon_target_sec": goal_marathon, "bq": res["bq"], "step_seconds": g.step_seconds or STEP_SEC},
           "estimate_marathon_sec": est, "steps": out_steps, "race_history": history,
           "history": checkpoint_history(history, series), "current_index": current_idx, "bq_available": True}
    out["board"] = board_view(out, today)
    out["setup"] = setup_payload(session, user, today)
    return out


def clock(sec: int) -> str:
    """h:mm[:ss] marathon-style clock; seconds only when non-zero."""
    sec = int(round(sec))
    h, m, x = sec // 3600, (sec % 3600) // 60, sec % 60
    return "%d:%02d" % (h, m) + (":%02d" % x if x else "")


def parse_clock(text: Any) -> Optional[int]:
    """'3:59:00' or '3:59' (h:mm) to seconds; None when not a time."""
    try:
        p = [int(x) for x in str(text).strip().split(":")]
    except ValueError:
        return None
    if len(p) == 3 and 0 <= p[1] < 60 and 0 <= p[2] < 60 and p[0] >= 0:
        return p[0] * 3600 + p[1] * 60 + p[2]
    if len(p) == 2 and 0 <= p[1] < 60 and p[0] >= 0:
        return p[0] * 3600 + p[1] * 60
    return None


def step_label(target_sec: int) -> str:
    """"sub-4:00" label: the next whole minute above the target time."""
    mins = -(-int(target_sec) // 60)
    return "sub-%d:%02d" % (mins // 60, mins % 60)


def home_line(payload: dict) -> Optional[dict]:
    """One-line Home card: next step, its race and checkpoint count."""
    i = payload.get("current_index")
    if not payload.get("goal") or i is None:
        return None
    s = payload["steps"][i]
    t = s["target_sec"]
    return {"target_sec": t, "label": step_label(t), "race_name": s.get("race_name"), "met": s["met"], "of": s["of"]}


# ── Board 21b view model: every figure and label is built here, the page only paints it ──────────
MARGIN_STEP_SEC = 30
TIME_STEP_SEC = 60
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _month(iso: Optional[str]) -> Optional[str]:
    try:
        return _MONTHS[date.fromisoformat(str(iso)[:10]).month - 1]
    except (ValueError, TypeError):
        return None


def _short_date(iso: str) -> str:
    d = date.fromisoformat(str(iso)[:10])
    return "%d %s" % (d.day, _MONTHS[d.month - 1])


def _num(v: float) -> str:
    return ("%g" % round(v, 1))


def checkpoint_view(row: dict, cp: dict, step_date: Optional[str]) -> dict:
    """One checkpoint as the board shows it: label, bar %, now → needed, status chip."""
    key, have, need = row["key"], row["have"], row["need"]
    if key == "half":
        now_s = clock(have) if have is not None else "no data"
        need_s = "≤ " + clock(need)
        pct = min(100, round(100 * need / have)) if have else 0
    elif key == "ctl":
        now_s = _num(have) if have is not None else "no data"
        need_s = "%d–%d" % (cp["ctl_min"], cp["ctl_max"]) if cp.get("ctl_min") is not None else "n/a"
        pct = min(100, round(100 * have / need)) if have and need else 0
    elif key == "weight":
        now_s = (_num(have) + " kg") if have is not None else "no data"
        need_s = "≤ %s kg" % _num(need)
        pct = min(100, round(100 * need / have)) if have else 0
    else:
        now_s = (_num(have) + " km") if have is not None else "no data"
        need_s = "%s km" % _num(need)
        pct = min(100, round(100 * have / need)) if have and need else 0
    if row["met"]:
        pct, kind, text = 100, "met", "✓ met" + (" " + _short_date(row["met_on"]) if row.get("met_on") else "")
    elif have is None or pct == 0:
        kind, text = "idle", "not started"
    elif key in ("longest", "mp") and _month(step_date):
        kind, text = "by", "by " + _month(step_date)
    else:
        kind, text = "progress", "in progress"
    return {"key": key, "label": row["label"], "now": now_s, "need": need_s, "pct": pct, "met": row["met"],
            "status": {"kind": kind, "text": text}}


def board_view(payload: dict, today: date) -> Optional[dict]:
    """Milestone row (Now → goal) and the current step's checkpoint rows for the active state."""
    goal, steps = payload.get("goal"), payload.get("steps") or []
    if not goal or payload.get("error") or not steps:
        return None
    est = payload.get("estimate_marathon_sec")
    last = len(steps) - 1
    nodes = [{"kind": "now", "pill": clock(est) if est else "now", "title": "Now", "sub": "race estimate" if est else "no estimate yet"}]
    cur = payload.get("current_index")
    for i, s in enumerate(steps):
        t = s["target_sec"]
        is_goal = i == last
        title = ("BQ " + clock(t)) if is_goal and goal.get("bq") else step_label(t).replace("sub-", "Sub-") if not is_goal else clock(t)
        when = s.get("race_name")
        if when and s.get("date"):
            when += " · " + _short_date(s["date"])
        elif s.get("date"):
            when = str(s["date"])[:4]
        elif is_goal and goal.get("target_year"):
            when = ("Boston %d" if goal.get("bq") else "%d") % goal["target_year"]
        nodes.append({"kind": "current" if i == cur else ("done" if s["state"] == "done" else "later"),
                      "pill": step_label(t) if i == cur else clock(t), "title": title, "sub": when or "no date",
                      "step": i, "met": s["state"] == "done", "race_id": s.get("race_id"), "needs_race": not s.get("race_id")})
    out = {"nodes": nodes, "goal_title": ("Boston qualifier" if goal.get("bq") else {"marathon": "Marathon time", "custom": "Custom"}[goal["type"]])
           + " (%s)" % clock(goal["marathon_target_sec"] if goal["type"] != "custom" else goal["target_sec"]),
           "sub": "%d steps from your estimate · the current step’s checkpoints update from your data" % len(steps), "current": None}
    if cur is not None:
        s = steps[cur]
        cps = [checkpoint_view(r, s["checkpoints"], s.get("date")) for r in s["status"]]
        t = step_label(s["target_sec"]).replace("sub-", "Sub-")
        out["current"] = {"title": t + (" at " + s["race_name"] if s.get("race_name") else "") + (" · " + _short_date(s["date"]) if s.get("date") else ""),
                          "met": s["met"], "of": s["of"], "met_text": "%d of %d met" % (s["met"], s["of"]), "checkpoints": cps}
    return out


def bq_preview(session, user, year: int, margin_sec: Optional[int], today: date) -> dict:
    """The aim chip for the setup card: standard, margin, aim and pace, all from bq_target."""
    try:
        b = bq_target(birth_date=user.birth_date, category=getattr(user, "athlete_category", None), year=year,
                      margin_sec=margin_sec, standards=load_standards(session))
    except BQUnavailable as e:
        return {"available": False, "error": str(e), "year": year}
    m = b["margin_sec"]
    return {"available": True, "year": year, "age": b["age"], "age_group": b["age_group"], "category": b["category"],
            "standard_sec": b["standard_sec"], "standard": clock(b["standard_sec"]), "margin_sec": m, "margin": clock_ms(m),
            "margin_prev": max(0, m - MARGIN_STEP_SEC), "margin_next": min(3600, m + MARGIN_STEP_SEC),
            "aim_sec": b["target_sec"], "aim": clock(b["target_sec"]), "pace": pace_text(b["target_sec"], MARATHON_KM),
            "race_day": b["race_day"]}


def clock_ms(sec: int) -> str:
    return "%d:%02d" % (int(sec) // 60, int(sec) % 60)


def pace_text(sec: int, km: float) -> str:
    p = round(sec / km)
    return "%d:%02d/km" % (p // 60, p % 60)


def time_preview(text: Any, km: float = MARATHON_KM) -> dict:
    """Time-input stepper state: parsed seconds, a clean clock, ±1 min neighbours and the pace."""
    sec = parse_clock(text)
    if sec is None or not 600 <= sec <= 100 * 3600:
        return {"valid": False}
    return {"valid": True, "sec": sec, "text": clock_hms(sec), "prev": clock_hms(max(600, sec - TIME_STEP_SEC)),
            "next": clock_hms(sec + TIME_STEP_SEC), "pace": pace_text(sec, km)}


def clock_hms(sec: int) -> str:
    return "%d:%02d:%02d" % (int(sec) // 3600, (int(sec) % 3600) // 60, int(sec) % 60)


def setup_payload(session, user, today: date) -> dict:
    """Everything the empty-state card needs: years, the user's races, BQ profile + aim for the default year."""
    from backend.models import Race

    y0 = today_year(today)
    races = (session.query(Race).filter(Race.user_id == user.id, Race.race_date >= today).order_by(Race.race_date).all())
    year = y0
    prev = bq_preview(session, user, year, None, today)
    return {"years": [y0 + i for i in range(6)], "default_year": year,
            "races": [{"id": str(r.id), "name": r.name, "date": r.race_date.isoformat()} for r in races],
            "bq": prev, "time": time_preview("3:59:00"), "profile_link": "/settings"}


def today_year(today: date) -> int:
    """Default BQ year: next Boston race day still ahead (this year until Patriots' Day, then next year)."""
    return today.year if today <= boston_race_day(today.year) else today.year + 1
