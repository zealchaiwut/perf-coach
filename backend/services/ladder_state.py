"""#2273 ladder state: step rules (one function), stored state and the starting-step suggestion.

Steps and ladders come from slot_catalog; execution from services/execution.py. No maths
is copied: this module only decides which step comes next.
"""
from __future__ import annotations

import re
import statistics
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from backend.services import slot_catalog
from backend.services.execution import ZONE_PLAN_RPE, _prefs_dict, band_range, execution_score
from backend.services.lap_classify import classify_laps

LADDER_SLOTS = ("threshold", "intervals", "race_pace")
SOURCES = ("suggested", "confirmed", "auto")
BREAK_DAYS = 10
WORK_RATIO = 0.90  # a lap at or above the tempo band counts as a work rep
# run_subtype -> ladder slot, for sessions with no planned link
_SUBTYPE_SLOT = {"intervals": "intervals", "interval": "intervals", "hills": "intervals",
                 "tempo": "threshold", "threshold": "threshold", "race_pace": "race_pace"}


def step_ids(slot: str) -> list[str]:
    """Ladder step ids in order; the taper sharpener sits outside progression."""
    return [s["id"] for s in slot_catalog.ladder(slot) if s["variant"] != "taper_sharpener"]


def step_rule(slot: str, current: str, *, execution_pct: Optional[float] = None,
              work_done_pct: Optional[float] = None, rpe: Optional[float] = None,
              planned_rpe: Optional[float] = None, cut_short: bool = False, pain: bool = False,
              missed: bool = False, downgraded: bool = False, deload: bool = False,
              days_since_run: Optional[int] = None, faster_in_a_row: bool = False) -> dict[str, Any]:
    """The one step-rule function. Returns action, next step, reps note and threshold flag.

    Order: break > deload > step back > repeat > step up. ``faster_in_a_row`` means the
    session and the one before were both faster than the band at or below planned RPE.
    """
    ids = step_ids(slot)
    i = ids.index(current)
    gap = (rpe - planned_rpe) if rpe is not None and planned_rpe is not None else 0

    def out(action, idx, reason, **kw):
        return {"action": action, "step": ids[max(0, min(idx, len(ids) - 1))], "reason": reason,
                "fewer_reps": kw.get("fewer_reps", False),
                "threshold_suggestion": kw.get("threshold_suggestion", False)}

    if days_since_run is not None and days_since_run > BREAK_DAYS:
        return out("back", i - 2, "break of more than 10 days")
    if deload:
        return out("back", i - 1, "deload week", fewer_reps=True)
    if pain:
        return out("back", i - 1, "pain note")
    if execution_pct is not None and execution_pct < 60:
        return out("back", i - 1, "execution below 60%")
    if gap >= 3:
        return out("back", i - 1, "RPE 3 or more above plan")
    if missed:
        return out("repeat", i, "missed, not made up")
    if downgraded:
        return out("repeat", i, "run type corrected to a lower type")
    if cut_short:
        return out("repeat", i, "cut short")
    if execution_pct is not None and execution_pct < 80:
        return out("repeat", i, "execution 60-80%")
    if gap >= 1:
        return out("repeat", i, "RPE 1-2 above plan")
    if (execution_pct is not None and execution_pct >= 80 and work_done_pct is not None
            and work_done_pct >= 90 and gap <= 0):
        return out("up", i + 1, "step up", threshold_suggestion=bool(faster_in_a_row))
    return out("repeat", i, "not enough evidence to step up")


def faster_two_in_a_row(recent: list[dict]) -> bool:
    """True when the two latest sessions (newest first) were faster than the band at/below planned RPE."""
    last = recent[:2]
    return len(last) == 2 and all(
        r.get("faster_than_band") and r.get("rpe") is not None and r.get("planned_rpe") is not None
        and r["rpe"] <= r["planned_rpe"] for r in last)


def planned_rpe_for(slot: str, step_id: str) -> int:
    step = slot_catalog.get_step(step_id)
    return ZONE_PLAN_RPE.get(step["zone"] if step else "", 6)


# ── stored state ────────────────────────────────────────────────────────────

def get_state(session, user_id) -> dict[str, dict]:
    from backend.models import UserLadderState

    rows = session.query(UserLadderState).filter(UserLadderState.user_id == user_id).all()
    return {r.slot: {"slot": r.slot, "step": r.step, "source": r.source,
                     "updated_at": r.updated_at.isoformat() if r.updated_at else None} for r in rows}


def set_state(session, user_id, slot: str, step: str, source: str) -> dict:
    from backend.models import UserLadderState

    row = session.query(UserLadderState).filter(
        UserLadderState.user_id == user_id, UserLadderState.slot == slot).first()
    now = datetime.now(timezone.utc)
    if row is None:
        row = UserLadderState(user_id=user_id, slot=slot, step=step, source=source, updated_at=now)
        session.add(row)
    else:
        row.step, row.source, row.updated_at = step, source, now
    session.commit()
    return {"slot": slot, "step": step, "source": source, "updated_at": now.isoformat()}


# ── starting step ───────────────────────────────────────────────────────────

def _step_work_seconds(step: dict, thr_pace: Optional[float]) -> float:
    """Total work seconds of a step (metre reps at about 92% of threshold pace per km)."""
    reps, work, unit = step["reps"], step["work"], step["work_unit"]
    if unit == "min":
        return reps * work * 60.0
    if unit == "s":
        return reps * work * 1.0
    pace = (thr_pace or 330.0) * 0.92
    return reps * work / 1000.0 * pace


def match_step(slot: str, observed_seconds: float, thr_pace: Optional[float], execution_pct: Optional[float]) -> str:
    """Highest step the observed work covers; the next one when it is well past it.

    "Well past" = more than 1.5x the covered step's work, and execution is not poor.
    """
    steps = [s for s in slot_catalog.ladder(slot) if s["variant"] != "taper_sharpener"]
    secs = [_step_work_seconds(s, thr_pace) for s in steps]
    covered = 0
    for i, sec in enumerate(secs):
        if observed_seconds >= sec * 0.95:
            covered = i
    if (covered + 1 < len(steps) and observed_seconds > secs[covered] * 1.5
            and (execution_pct is None or execution_pct >= 60)):
        covered += 1
    return steps[covered]["id"]


_NAME_REPS = re.compile(
    r"(?:(?P<n1>\d+)\s*[x×]\s*(?P<a1>\d+(?:\.\d+)?)\s*(?P<u1>min|mins|minutes|m|s|sec)\b"
    r"|(?P<a2>\d+(?:\.\d+)?)\s*(?P<u2>min|mins|minutes|m|s|sec)\s*[x×]\s*(?P<n2>\d+)\b)", re.I)
_INCLINE_WORDS = ("incline", "hill", "treadmill")


def _name_reps(name: Optional[str]) -> Optional[tuple[int, float]]:
    """(reps, rep_seconds) written in a workout name such as '5 x 6 mins'; None when absent."""
    m = _NAME_REPS.search(name or "")
    if not m:
        return None
    reps, amount, unit = m.group("n1") or m.group("n2"), m.group("a1") or m.group("a2"), (m.group("u1") or m.group("u2")).lower()
    if unit in ("s", "sec"):
        return int(reps), float(amount)
    whole, _, frac = amount.partition(".")
    if len(frac) == 2:  # "1.30 mins" is 1 min 30 s
        return int(reps), int(whole) * 60 + int(frac)
    return int(reps), float(amount) * 60


def _planned_reps(planned: Optional[dict]) -> Optional[dict]:
    """Rep structure of the matched planned session (its ladder step), when it has one."""
    step = slot_catalog.get_step((planned or {}).get("ladder_step") or "")
    if not step or step.get("work_unit") not in ("min", "s"):
        return None
    sec = float(step["work"]) * (60 if step["work_unit"] == "min" else 1)
    return {"reps": int(step["reps"]), "rep_seconds": sec, "rep_meters": None,
            "work_seconds": sec * step["reps"], "ratio": None, "slot": step["slot"], "source": "plan"}


def _auto_laps(laps) -> bool:
    """True when the laps are uniform distance auto-laps (every km), which cannot show reps."""
    ds = [float(sp.distance_km) for sp in laps[:-1] if getattr(sp, "distance_km", None)]
    return len(laps) >= 5 and len(ds) >= len(laps) - 1 and all(abs(d - ds[0]) <= 0.02 * ds[0] for d in ds)


def detect_work_reps(splits, prefs: dict, *, name: Optional[str] = None,
                     planned: Optional[dict] = None) -> Optional[dict]:
    """Work-rep structure of one run, read in this order (#2337):

    1. the planned structure, when the workout is matched to a planned session;
    2. the laps: consecutive work laps are one rep (auto-laps that split a rep merge), and
       warm-up, cool-down and recovery laps (below the tempo band) are left out;
    3. the reps in the workout name ("5 x 6 mins"), only to confirm the laps or break a tie
       (one merged block that the name splits). Never the name alone when the laps disagree.

    Effort is judged by lap power against CP (ftp_w) when power exists, else pace, else HR; on
    an incline or hill session without power, heart rate is preferred over flat pace.
    Continuous runs (work > 80% of the time) and runs with no work laps return None.
    """
    laps = list(splits or [])
    if not laps:
        return None
    use = dict(prefs)
    lowered = (name or "").lower()
    if (any(w in lowered for w in _INCLINE_WORDS) and use.get("threshold_hr")
            and not any(getattr(sp, "avg_power", None) for sp in laps)):
        use["threshold_pace_seconds_per_km"] = None  # flat pace misreads incline
    cls = classify_laps(laps, use)
    nm0 = _name_reps(name)
    if _auto_laps(laps) and nm0 and nm0[0] > 1 and not _planned_reps(planned):
        # Uniform km auto-laps carry no rep structure: read the reps from the workout name,
        # and the slot from the rep length (tempo-length reps are Threshold, shorter are Intervals).
        sec = nm0[1]
        rs = sorted((c["ratio"] for c in cls if c["ratio"] is not None), reverse=True)
        k = max(1, round(nm0[0] * sec / (sum(sp.duration_seconds or 0 for sp in laps) / len(laps))))
        ratio = float(statistics.mean(rs[:k])) if rs else 1.0
        return {"reps": nm0[0], "rep_seconds": sec, "rep_meters": None, "work_seconds": nm0[0] * sec,
                "ratio": ratio, "slot": "threshold" if sec >= 300 else "intervals", "source": "name"}
    groups: list[list[tuple[Any, float]]] = []
    prev_work = False
    for sp, c in zip(laps, cls):
        is_work = c["ratio"] is not None and c["ratio"] >= WORK_RATIO and (sp.duration_seconds or 0) > 0
        if is_work:
            if prev_work:
                groups[-1].append((sp, c["ratio"]))
            else:
                groups.append([(sp, c["ratio"])])
        prev_work = is_work
    total = sum((sp.duration_seconds or 0) for sp in laps)
    planned_rep = _planned_reps(planned)
    if not groups:
        return None
    secs = [float(sum(sp.duration_seconds for sp, _ in g)) for g in groups]
    if total <= 0 or sum(secs) / total > 0.8:
        return None
    ratios = [r for g in groups for _, r in g]
    ratio = float(statistics.median(ratios))
    if planned_rep:
        return {**planned_rep, "ratio": ratio}
    source = "laps"
    nm = _name_reps(name)
    if nm and len(groups) == 1 and nm[0] > 1 and abs(secs[0] - nm[0] * nm[1]) <= 0.25 * nm[0] * nm[1]:
        secs = [secs[0] / nm[0]] * nm[0]  # one block the name splits into its reps
        source = "name"
    elif nm and len(groups) == nm[0]:
        source = "laps+name"
    dists = [sum(float(sp.distance_km) * 1000 for sp, _ in g if getattr(sp, "distance_km", None)) for g in groups]
    dists = [d for d in dists if d]
    return {"reps": len(secs), "rep_seconds": statistics.median(secs), "rep_meters": statistics.median(dists) if dists else None,
            "work_seconds": sum(secs), "ratio": ratio, "source": source}


def structure_slot(rep: dict) -> Optional[str]:
    """Ladder slot of a detected structure from its work intensity and rep length.

    Tempo-intensity reps (below the hard band) of 5 minutes or longer are Threshold, not Intervals.
    """
    if rep.get("slot"):
        return rep["slot"]
    r = rep["ratio"]
    if r < 1.06 and rep["rep_seconds"] >= 300:
        return "threshold"
    if r >= 1.06 or (r >= 1.0 and rep["reps"] >= 4 and rep["rep_seconds"] <= 240):
        return "intervals"
    if r >= 1.0 or rep["reps"] >= 1:
        return "threshold"
    return None


def _is_race(w, races: list) -> bool:
    """A race never counts: linked to a race, typed as one, or matching a completed race by date and distance."""
    if (w.workout_type or "").lower() == "race" or (getattr(w, "run_subtype", None) or "") == "race":
        return True
    for r in races:
        if getattr(r, "workout_id", None) == w.id or getattr(r, "addon_workout_id", None) == w.id:
            return True
        if r.race_date == w.workout_date and r.distance_km and w.distance_km:
            rk, wk = float(r.distance_km), float(w.distance_km)
            if rk > 0 and abs(wk - rk) / rk <= 0.1:
                return True
    return False


def _rep_text(rep: dict) -> str:
    n = rep["reps"]
    sec = rep["rep_seconds"]
    return f"{n} × {round(sec / 60)} min" if sec >= 90 else f"{n} × {round(sec)} s"


def starting_step_suggestion(session, user_id, today: date) -> dict[str, dict]:
    """Per ladder: the suggested start from the last 8 weeks of runs, matched by rep structure (3 queries).

    Any run counts, whatever its name or subtype, when its laps show work reps; a run tagged
    race_pace keeps the race-pace ladder. ``sessions`` lists the matched runs for the banner.
    """
    from backend.models import PlannedSession, Race, UserPreferences, Workout, WorkoutSplit

    since = today - timedelta(weeks=8)
    prefs = _prefs_dict(session.query(UserPreferences).filter(UserPreferences.user_id == user_id).first())
    thr = prefs.get("threshold_pace_seconds_per_km")
    ws = (session.query(Workout)
          .filter(Workout.user_id == user_id, Workout.workout_type == "run",
                  Workout.workout_date >= since, Workout.workout_date <= today).all())
    splits: dict[Any, list] = {}
    if ws:
        for sp in (session.query(WorkoutSplit).filter(WorkoutSplit.workout_id.in_([w.id for w in ws]))
                   .order_by(WorkoutSplit.split_index).all()):
            splits.setdefault(sp.workout_id, []).append(sp)
    races = session.query(Race).filter(Race.user_id == user_id, Race.status == "done").all()
    planned: dict[Any, dict] = {}
    if ws:
        for ps in (session.query(PlannedSession)
                   .filter(PlannedSession.matched_workout_id.in_([w.id for w in ws])).all()):
            planned[ps.matched_workout_id] = ps.session_v2 or {}
    observed: dict[str, list[tuple[float, Optional[float], str, str, str]]] = {s: [] for s in LADDER_SLOTS}
    for w in ws:
        if _is_race(w, races):
            continue
        rep = detect_work_reps(splits.get(w.id, []), prefs, name=w.name, planned=planned.get(w.id))
        if rep is None:
            continue
        slot = "race_pace" if w.run_subtype == "race_pace" else structure_slot(rep)
        if slot not in observed:
            continue
        if not splits.get(w.id):
            continue
        ex = execution_score(splits[w.id], prefs, slot_catalog.get_slot(slot)["zone"])
        observed[slot].append((rep["work_seconds"], ex["execution_pct"] if ex else None,
                               w.workout_date.isoformat(), w.name or "Run", _rep_text(rep)))
    out: dict[str, dict] = {}
    for slot in LADDER_SLOTS:
        obs = observed[slot]
        if obs:
            best = max(obs, key=lambda o: o[0])
            execs = [o[1] for o in obs if o[1] is not None]
            step = match_step(slot, best[0], thr, statistics.mean(execs) if execs else None)
            out[slot] = {"slot": slot, "step": step, "basis": f"{len(obs)} quality sessions, best {best[2]}",
                         "sessions": [{"date": o[2], "name": o[3], "reps": o[4]}
                                      for o in sorted(obs, key=lambda o: o[2], reverse=True)]}
        else:
            out[slot] = {"slot": slot, "step": step_ids(slot)[0], "basis": "no usable quality session in 8 weeks, start at the first step",
                         "sessions": []}
    return out


def _lo(zone: str) -> float:
    return band_range(zone)[0]


def ladder_overview(session, user_id, today: date) -> dict[str, dict]:
    """Stored state per ladder; missing ladders get their suggestion stored as ``suggested``."""
    state = get_state(session, user_id)
    # missing and still-unconfirmed ladders are recalculated; confirmed / auto steps are never touched
    todo = [s for s in LADDER_SLOTS if s not in state or state[s].get("source") == "suggested"]
    if todo:
        sugg = starting_step_suggestion(session, user_id, today)
        for s in todo:
            if s in state and state[s]["step"] == sugg[s]["step"]:
                state[s] = {**state[s], "basis": sugg[s]["basis"]}
            else:
                state[s] = {**set_state(session, user_id, s, sugg[s]["step"], "suggested"), "basis": sugg[s]["basis"]}
    return {s: state[s] for s in LADDER_SLOTS}


# ── session completion (#2302) ──────────────────────────────────────────────

def _is_deload_week(session, user_id, workout_date: date, today: date) -> bool:
    """Deload flag from the plan's own cycle rule (load_plan.is_deload_cycle_week); 1 query."""
    from backend.models import TrainingPlan
    from backend.services.load_plan import is_deload_cycle_week

    plan = session.query(TrainingPlan).filter(TrainingPlan.user_id == user_id).first()
    if plan is None or not plan.deload_enabled:
        return False
    mon = lambda d: d - timedelta(days=d.weekday())  # noqa: E731
    week_index = 1 - (mon(today) - mon(workout_date)).days // 7
    return is_deload_cycle_week(week_index, deload_enabled=True,
                                deload_start_week=plan.deload_start_week or 4)


def on_session_reviewed(session, user_id, workout, today: date) -> Optional[dict]:
    """Apply ``step_rule`` when a quality session is confirmed; update ladder state (source auto).

    Needs a done workout linked to a planned ladder step with a scorable execution; returns
    None otherwise. Applied once per workout (``execution.ladder_applied``). A "repeat"
    leaves the stored step alone. When the rule flags the threshold suggestion, the flag is
    stored on the workout's execution and surfaced by GET /api/thresholds/suggestions.
    """
    from backend.models import PlannedSession, Workout
    from backend.services.execution import ensure_execution

    ex = getattr(workout, "execution", None)
    planned = (session.query(PlannedSession)
               .filter(PlannedSession.user_id == user_id, PlannedSession.matched_workout_id == workout.id).first())
    if ex is None and planned is not None:
        ex = ensure_execution(session, workout, planned)
    if not ex or ex.get("ladder_applied") or ex.get("slot") not in LADDER_SLOTS:
        return None
    slot, planned_step = ex["slot"], ex["step"]
    if planned_step not in step_ids(slot):
        return None
    current = (get_state(session, user_id).get(slot) or {}).get("step") or planned_step
    if current not in step_ids(slot):
        current = planned_step
    p_rpe = planned_rpe_for(slot, planned_step)
    rpe = workout.session_effort
    prev = (session.query(Workout.workout_date)
            .filter(Workout.user_id == user_id, Workout.workout_type == "run",
                    Workout.workout_date < workout.workout_date)
            .order_by(Workout.workout_date.desc()).first())
    days_since = (workout.workout_date - prev[0]).days if prev else None
    this = {"faster_than_band": ex.get("faster_than_band"), "rpe": rpe, "planned_rpe": p_rpe}
    earlier = [w.execution
               for w in (session.query(Workout)
                         .filter(Workout.user_id == user_id, Workout.execution.isnot(None),
                                 Workout.workout_date < workout.workout_date)
                         .order_by(Workout.workout_date.desc()).limit(3).all())
               if (w.execution or {}).get("slot") == slot][:1]
    faster = faster_two_in_a_row([this] + earlier)
    result = step_rule(
        slot, current, execution_pct=ex.get("execution_pct"), work_done_pct=ex.get("work_done_pct"),
        rpe=rpe, planned_rpe=p_rpe, pain=bool(planned is not None and planned.short_reason == "pain"),
        cut_short=bool(planned is not None and planned.short_reason),
        deload=_is_deload_week(session, user_id, workout.workout_date, today),
        days_since_run=days_since, faster_in_a_row=faster)
    if result["action"] != "repeat" and result["step"] != current:
        set_state(session, user_id, slot, result["step"], "auto")
    workout.execution = {**ex, "rpe": rpe, "planned_rpe": p_rpe, "ladder_applied": True,
                         "threshold_suggestion": result["threshold_suggestion"]}
    session.commit()
    return {"slot": slot, **result}


def threshold_suggestion_raised(session, user_id, today: date) -> bool:
    """True when the latest scored session (last 28 days) triggered the S-1 threshold suggestion."""
    from backend.models import Workout

    w = (session.query(Workout)
         .filter(Workout.user_id == user_id, Workout.execution.isnot(None),
                 Workout.workout_date >= today - timedelta(days=28))
         .order_by(Workout.workout_date.desc()).first())
    return bool(w is not None and (w.execution or {}).get("threshold_suggestion"))


# ── Performance › Season panel (#2283) ──────────────────────────────────────

RULES_NOTE = ("Step up: ≥ 80% reps on target and RPE ≤ plan · Repeat: 60–80% or RPE +1–2 · "
              "Step back: < 60%, RPE +3 or a pain note · break > 10 days: 2 steps back.")
_OUTCOME = {"up": "stepped up", "repeat": "repeat", "back": "stepped back"}
_DECISION = {"up": "step up", "repeat": "repeat", "back": "step back"}
_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _last_line(w, ex: dict) -> Optional[dict]:
    """The last scored session of a ladder as display fields; the outcome comes from step_rule."""
    step_id = ex.get("step")
    slot = ex.get("slot")
    if slot not in LADDER_SLOTS or step_id not in step_ids(slot):
        return None
    d = w.workout_date
    p_rpe = ex.get("planned_rpe") or planned_rpe_for(slot, step_id)
    rpe = ex.get("rpe") if ex.get("rpe") is not None else w.session_effort
    rule = step_rule(slot, step_id, execution_pct=ex.get("execution_pct"), work_done_pct=ex.get("work_done_pct"),
                     rpe=rpe, planned_rpe=p_rpe)
    rel = "=" if rpe is None or rpe == p_rpe else ("above" if rpe > p_rpe else "below")
    ep = ex.get("execution_pct")
    return {"step": step_id, "date": d.isoformat(), "date_label": f"{_DAYS[d.weekday()]} {d.day} {_MONTHS[d.month - 1]}",
            "name": w.name, "reps_on_target": ex.get("reps_on_target"), "reps_total": ex.get("reps_total"),
            "rpe": rpe, "planned_rpe": p_rpe, "rpe_vs_plan": rel, "outcome": _OUTCOME[rule["action"]],
            "execution_pct": round(ep) if ep is not None else None, "decision": _DECISION[rule["action"]]}


def _step_words(step_id: str, thresholds: dict, zones: Optional[dict], goal_pace: Optional[dict] = None) -> dict[str, Any]:
    """One step as words: the session title, pace / power from the profile, and its full session lines.

    Built by session_builder.build_quality (the owner of pace, power and distance); nothing is computed here.
    """
    from backend.services import session_builder

    step = slot_catalog.get_step(step_id)
    built = session_builder.build_quality(step, thresholds, zones)
    work = next((s for s in built["sections"] if s["type"] in ("interval", "run_main")), None)
    if work is not None and step["slot"] == "race_pace":  # goal race pace of the next A race, never the tempo zone
        from backend.services.run_derive import zone_view
        zv = zone_view("race_pace", {"thresholds": thresholds, "zones": zones, "goal_pace": goal_pace})
        work["target"] = {**work["target"], "zone": "race_pace", "pace": zv["pace"], "power": zv["power"],
                          "pace_text": zv["pace_text"], "power_text": zv["power_text"]}
    tgt = (work or {}).get("target") or {}
    at = " · ".join(t for t in (tgt.get("pace_text"), tgt.get("power_text")) if t)
    lines = []
    for sec in built["sections"]:
        t = sec.get("target") or {}
        bits = [sec.get("name") or sec["type"]] + [x for x in (t.get("pace_text"), t.get("power_text")) if x]
        lines.append(" · ".join(bits))
    return {"id": step_id, "title": built["title"], "at": at,
            "words": f"{built['title']} at {at}" if at else built["title"],
            "minutes": built["minutes"], "km": built["km"], "lines": lines}


def _banner(session, user_id, today: date, state: dict) -> Optional[dict]:
    """S-5 suggestion banner while any ladder is still unconfirmed (source suggested)."""
    if not any(state[s].get("source") == "suggested" for s in LADDER_SLOTS):
        return None
    try:
        sugg = starting_step_suggestion(session, user_id, today)
        sources = [f"{s.replace('_', ' ').capitalize()}: {sugg[s]['basis']}" for s in LADDER_SLOTS]
    except Exception:  # noqa: BLE001
        session.rollback()
        sources = []
    steps = " · ".join(state[s]["step"] for s in LADDER_SLOTS)
    matched = {s: sugg[s].get("sessions", []) for s in LADDER_SLOTS} if sources else {}
    return {"steps": {s: state[s]["step"] for s in LADDER_SLOTS}, "sources": sources, "sessions": matched,
            "text": f"We suggest {steps} from your last 8 weeks"}


LADDER_TITLE = {"threshold": "Threshold", "intervals": "Intervals", "race_pace": "Race pace"}
LADDER_DESC = {"threshold": "Tempo and threshold reps that build time at your threshold.",
               "intervals": "Short fast reps that lift your top end.",
               "race_pace": "Blocks at your goal race pace for the next A race."}
def _short_label(step: dict) -> str:
    """Board node label under a step: 20′, 2×12′, 6×800 (work_label is the owner of the work text)."""
    from backend.services.week_slots import work_label

    reps, unit = int(step["reps"]), step.get("work_unit") or "min"
    work = work_label(step).replace(" min", "′").replace(" km", " km").replace(" m", "").replace(" s", "″")
    return work if reps == 1 else f"{reps}×{work}"


_CHIP = {"step up": ("↑", "stepped up"), "repeat": ("=", "repeat"), "step back": ("↓", "stepped back")}


def _next_planned(session, user_id, today: date) -> dict[str, dict]:
    """Per ladder: the next planned session (date label + state) from the plan, one query."""
    from backend.models import PlannedSession

    rows = (session.query(PlannedSession)
            .filter(PlannedSession.user_id == user_id, PlannedSession.planned_date >= today)
            .order_by(PlannedSession.planned_date.asc()).limit(60).all())
    out: dict[str, dict] = {}
    for r in rows:
        v2 = getattr(r, "session_v2", None)
        v2 = v2 if isinstance(v2, dict) else {}
        slot = v2.get("slot") or (getattr(r, "structure", None) or {}).get("slot")
        if slot in LADDER_SLOTS and slot not in out and getattr(r, "planned_date", None):
            d = r.planned_date
            out[slot] = {"date": d.isoformat(), "date_label": f"{_DAYS[d.weekday()]} {d.day} {_MONTHS[d.month - 1]}",
                         "state": getattr(r, "status", None) or "planned"}
    return out


def plan_status(session, user_id, today: date, slot: str, planned: Optional[dict], priority) -> dict[str, Any]:
    """#2334: one plan status per ladder. ``in_plan`` (date + state of the next planned session), ``priority``
    (first in the next draft) or ``none``; ``can_add`` says Add to plan is offered, ``suggested_from`` is the
    date the phase owner would allow it (None when the owner has none)."""
    if planned:
        from backend.services.v3_load_plan import monday as _monday

        return {"status": "in_plan", "date": planned["date"], "date_label": planned["date_label"],
                "week_start": _monday(date.fromisoformat(str(planned["date"])[:10])).isoformat(),
                "state": planned["state"], "can_add": False, "suggested_from": None}
    if priority is not None and priority.slot == slot:
        return {"status": "priority", "step": priority.step,
                "target_week": priority.target_week.isoformat() if priority.target_week else None,
                "can_add": False, "suggested_from": None}
    return {"status": "none", "can_add": True, "suggested_from": _suggested_from(session, user_id, today)}


def _suggested_from(session, user_id, today: date) -> Optional[str]:
    """First week from ``today`` whose phase allows quality (build / peak); None when the plan has no such week."""
    try:
        from backend.services.v3_load_plan import monday, plan_from_user

        plan = plan_from_user(session, user_id, today=monday(today))
        for w in plan.get("weeks") or []:
            if w["phase"] in ("build", "peak") and w["week_start"] >= monday(today):
                return w["week_start"].isoformat()
    except Exception:  # noqa: BLE001
        getattr(session, "rollback", lambda: None)()
    return None


def decision_chip(last: Optional[dict]) -> dict[str, str]:
    """Decision chip from the step-rule outcome of the last attempt; no attempt = no chip (#2334: the plan
    status says whether the ladder is in the plan, so there is no 'waiting' text here)."""
    if not last or last.get("decision") not in _CHIP:
        return {"symbol": "", "text": "", "kind": "none"}
    sym, text = _CHIP[last["decision"]]
    return {"symbol": sym, "text": text, "kind": last["decision"].replace(" ", "_")}


def season_panel(session, user_id, today: date) -> dict[str, Any]:
    """Quality ladders panel data: steps with done/current/next, last session line, rules note.

    Reads user_ladder_state and the stored execution (no new maths); 2 queries beyond the state read.
    """
    from backend.models import Workout

    state = ladder_overview(session, user_id, today)
    rows = (session.query(Workout)
            .filter(Workout.user_id == user_id, Workout.execution.isnot(None),
                    Workout.workout_date >= today - timedelta(weeks=12), Workout.workout_date <= today)
            .order_by(Workout.workout_date.desc()).limit(40).all())
    last: dict[str, Any] = {}
    for w in rows:
        s = (w.execution or {}).get("slot")
        if s in LADDER_SLOTS and s not in last:
            last[s] = w
    thresholds, zones, goal_pace = {}, None, None
    try:
        from backend.services.athlete_profile import athlete_profile
        prof = athlete_profile(session, user_id, today)
        thresholds, zones, goal_pace = prof["thresholds"], prof.get("zones"), prof.get("goal_pace")
    except Exception:  # noqa: BLE001
        session.rollback()
    try:
        planned = _next_planned(session, user_id, today)
    except Exception:  # noqa: BLE001
        session.rollback()
        planned = {}
    from backend.services import session_priority as _sp

    try:
        pr = _sp.get_priority(session, user_id)
    except Exception:  # noqa: BLE001
        getattr(session, "rollback", lambda: None)()
        pr = None
    out = []
    for slot in LADDER_SLOTS:
        ids = step_ids(slot)
        cur = state[slot]["step"]
        ci = ids.index(cur) if cur in ids else 0
        steps = [{"id": sid, "label": (slot_catalog.get_step(sid) or {}).get("label"),
                  "short": _short_label(slot_catalog.get_step(sid)),
                  "detail": _step_words(sid, thresholds, zones, goal_pace),
                  "status": "done" if i < ci else ("current" if i == ci else ("next" if i == ci + 1 else "later"))}
                 for i, sid in enumerate(ids)]
        w = last.get(slot)
        out.append({"slot": slot, "current": ids[ci], "next": ids[ci + 1] if ci + 1 < len(ids) else None,
                    "source": state[slot].get("source"), "steps": steps,
                    "unconfirmed": state[slot].get("source") == "suggested",
                    "now_text": f"{ids[ci]} · {steps[ci]['detail']['words']}",
                    "next_text": (f"{ids[ci + 1]} · {steps[ci + 1]['detail']['title']}" if ci + 1 < len(ids) else None),
                    "last": _last_line(w, w.execution) if w is not None else None})
        out[-1]["decision_chip"] = decision_chip(out[-1]["last"])
        out[-1]["next_planned"] = planned.get(slot)
        out[-1]["plan"] = plan_status(session, user_id, today, slot, planned.get(slot), pr)
        out[-1]["description"] = LADDER_DESC[slot]
        out[-1]["title"] = LADDER_TITLE[slot]
    return {"ladders": out, "rules": RULES_NOTE, "banner": _banner(session, user_id, today, state)}
