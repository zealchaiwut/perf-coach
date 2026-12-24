"""BB-4 race readiness: five checks, a verdict, one next step. No total score.

One owner of every number on the readiness card (board 24b). The pure functions take plain values so each check
and state is unit-testable; ``build_readiness`` reads the user's own data. Rules: docs/revamp/specs/readiness-spec.md.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Optional

from backend.services import race_warnings as rw

READY, WATCH, NOT_READY, NEUTRAL = "ready", "watch", "not_ready", "neutral"
VERDICTS = {READY: "Ready", WATCH: "On the way", NOT_READY: "Not ready"}

FITNESS_WATCH_PCT = 0.10          # up to 10 percent lower than the reference race: watch
FRESH_A_LOW, FRESH_A_HIGH = 5.0, 25.0
FRESH_B_LOW = 0.0
FRESH_MARGIN = 5.0                # outside the ready range by up to this much: watch
LONG_RUN_WATCH_SHARE = 0.9
LONG_RUN_WEEKS = 8
EASY_RPE_MAX = 6
SIMILAR_DISTANCE = (0.8, 1.25)
LONG_EFFORT_SECONDS = 2 * 3600
LONG_EFFORT_DAYS = 10
WEATHER_VALUES = ("cool", "mild", "hot")
CHECK_ORDER = ("fitness", "freshness", "long_runs", "races_nearby", "weather")


def _check(key, label, status, text, value=None, unit=None, step=None) -> dict[str, Any]:
    return {"key": key, "label": label, "status": status, "text": text, "value": value, "unit": unit, "next_step": step}


# ── The five checks (pure) ───────────────────────────────────────────────────

def fitness_check(projected: Optional[float], reference: Optional[float], reference_label: str) -> dict[str, Any]:
    if projected is None:
        return _check("fitness", "Fitness", WATCH, "No plan yet to project your fitness to race day.", None, "CTL",
                      "Set a season plan so fitness can be projected.")
    p = round(float(projected), 1)
    if reference is None or reference <= 0:
        return _check("fitness", "Fitness", READY, f"Projected {p:g} the day before. Nothing to compare with yet.", p, "CTL")
    r = round(float(reference), 1)
    if projected >= reference:
        return _check("fitness", "Fitness", READY, f"Projected {p:g}, at least the {r:g} before {reference_label}.", p, "CTL")
    if projected >= reference * (1 - FITNESS_WATCH_PCT):
        return _check("fitness", "Fitness", WATCH, f"Projected {p:g}, a little under the {r:g} before {reference_label}.", p, "CTL",
                      "Keep the planned weeks; do not skip sessions.")
    return _check("fitness", "Fitness", NOT_READY, f"Projected {p:g}, more than 10 percent under the {r:g} before {reference_label}.", p, "CTL",
                  "Fitness is behind the plan; talk to your coach about the goal or the weeks left.")


def freshness_check(projected_tsb: Optional[float], priority: str, planned_rpe: Optional[int]) -> dict[str, Any]:
    pri = str(priority or "A").upper()
    if pri == "C" and planned_rpe is not None and int(planned_rpe) <= EASY_RPE_MAX:
        return _check("freshness", "Freshness", NEUTRAL, "Not checked: a C race run easy.", None, "TSB")
    if projected_tsb is None:
        return _check("freshness", "Freshness", WATCH, "No plan yet to project freshness.", None, "TSB")
    v = round(float(projected_tsb), 1)
    lo, hi = (FRESH_A_LOW, FRESH_A_HIGH) if pri == "A" else (FRESH_B_LOW, None)
    shown = f"{v:+g}"
    if v >= lo and (hi is None or v <= hi):
        return _check("freshness", "Freshness", READY, f"Projected {shown} the day before.", v, "TSB")
    if v < lo:
        st = WATCH if v >= lo - FRESH_MARGIN else NOT_READY
        return _check("freshness", "Freshness", st, f"Projected {shown} the day before, under the {lo:+g} you want.", v, "TSB",
                      "Keep the taper easy; add no hard sessions in the last 10 days.")
    st = WATCH if v <= hi + FRESH_MARGIN else NOT_READY
    return _check("freshness", "Freshness", st, f"Projected {shown} the day before, more rested than needed.", v, "TSB",
                  "Do not cut the taper further; keep short strides.")


def longest_run_target_km(distance_km: Optional[float]) -> Optional[float]:
    """The goal ladder's longest_run_km for this race distance (owner: goal_ladder.step_checkpoints)."""
    if not distance_km:
        return None
    from backend.services.goal_ladder import step_checkpoints

    return step_checkpoints(1, est_sec=0, ref_ctl=None, index=0, count=1, distance_km=float(distance_km))["longest_run_km"]


def long_runs_check(longest_km: Optional[float], target_km: Optional[float]) -> dict[str, Any]:
    if target_km is None:
        return _check("long_runs", "Long runs", NEUTRAL, "No race distance to set a long-run target.", None, "km")
    t = round(float(target_km), 1)
    if longest_km is None:
        return _check("long_runs", "Long runs", NOT_READY, f"No run logged or planned in the {LONG_RUN_WEEKS} weeks before. Target {t:g} km.",
                      None, "km", f"Plan a long run of {t:g} km.")
    v = round(float(longest_km), 1)
    if v >= t:
        return _check("long_runs", "Long runs", READY, f"Longest run {v:g} km, target {t:g} km.", v, "km")
    if v >= t * LONG_RUN_WATCH_SHARE:
        return _check("long_runs", "Long runs", WATCH, f"Longest run {v:g} km, a little short of {t:g} km.", v, "km",
                      f"Add one long run of {t:g} km.")
    return _check("long_runs", "Long runs", NOT_READY, f"Longest run {v:g} km, target {t:g} km.", v, "km",
                  f"Build the long run toward {t:g} km.")


def races_nearby_check(warns: list[dict]) -> dict[str, Any]:
    lvl = rw.worst_level(warns)
    if lvl == "red":
        w = next(x for x in warns if x["level"] == "red")
        return _check("races_nearby", "Races nearby", NOT_READY, w["text"], len(warns), "warnings",
                      "Move a race, or run the nearer one easy.")
    if lvl == "amber":
        w = next(x for x in warns if x["level"] == "amber")
        return _check("races_nearby", "Races nearby", WATCH, w["text"], len(warns), "warnings", "Run the nearer races at RPE 6 or lower.")
    return _check("races_nearby", "Races nearby", READY, "No races too close.", 0, "warnings")


def weather_check(expected: Optional[str]) -> dict[str, Any]:
    if expected not in WEATHER_VALUES:
        return _check("weather", "Weather", NEUTRAL, "Expected weather not set.", None, None)
    if expected == "hot":
        return _check("weather", "Weather", WATCH, "Expected hot.", "hot", None, "Plan a slower start and extra fluids.")
    return _check("weather", "Weather", READY, f"Expected {expected}.", expected, None)


def verdict_for(checks: list[dict]) -> dict[str, Any]:
    """Never better than the worst counted check. Neutral checks do not count. No total score."""
    counted = [c for c in checks if c["status"] in (READY, WATCH, NOT_READY)]
    ready = sum(1 for c in counted if c["status"] == READY)
    worst = READY
    for c in counted:
        if c["status"] == NOT_READY:
            worst = NOT_READY
        elif c["status"] == WATCH and worst == READY:
            worst = WATCH
    step = next((c["next_step"] for key in CHECK_ORDER for c in counted if c["key"] == key and c["status"] == NOT_READY and c["next_step"]), None)
    if step is None:
        step = next((c["next_step"] for key in CHECK_ORDER for c in counted if c["key"] == key and c["status"] == WATCH and c["next_step"]), None)
    return {"verdict": VERDICTS[worst], "verdict_key": worst, "ready_count": ready, "counted": len(counted), "next_step": step}


def assemble(*, projected_ctl, reference_ctl, reference_label, projected_tsb, priority, planned_rpe, longest_km,
             distance_km, warnings, expected_weather) -> dict[str, Any]:
    checks = [
        fitness_check(projected_ctl, reference_ctl, reference_label),
        freshness_check(projected_tsb, priority, planned_rpe),
        long_runs_check(longest_km, longest_run_target_km(distance_km)),
        races_nearby_check(warnings),
        weather_check(expected_weather),
    ]
    return {"checks": checks, **verdict_for(checks)}


# ── Data (the user's own rows) ───────────────────────────────────────────────

def is_race_workout(w) -> bool:
    return str(getattr(w, "workout_type", "") or "").lower() == "race" or str(getattr(w, "run_subtype", "") or "").lower() == "race"


def counts_as_long_run(w, effort: Optional[int]) -> bool:
    """A race counts as a long run only when it was run easy at RPE 6 or lower (unknown effort: it does not count)."""
    if not is_race_workout(w):
        return True
    return effort is not None and int(effort) <= EASY_RPE_MAX


def run_km_rows(session, user_id, since: date, until: date) -> list[tuple[date, float]]:
    """(date, km) of every run in the window with the long-run rule applied. Merged duplicates are hidden, so counted once.

    Shared with the goal ladder so both use one rule (races only when run easy).
    """
    from backend.models import Race, Workout

    rows = (session.query(Workout).filter(Workout.user_id == user_id, Workout.hidden_at.is_(None),
                                          Workout.workout_date >= since, Workout.workout_date <= until,
                                          Workout.workout_type.ilike("%run%") | (Workout.workout_type == "race"),
                                          Workout.distance_km.isnot(None)).order_by(Workout.workout_date).all())
    linked_rpe = {w_id: rpe for w_id, rpe in session.query(Race.workout_id, Race.planned_rpe)
                  .filter(Race.user_id == user_id, Race.workout_id.isnot(None)).all()}
    out = []
    for w in rows:
        effort = w.session_effort if w.session_effort is not None else linked_rpe.get(w.id)
        if counts_as_long_run(w, effort):
            out.append((w.workout_date, float(w.distance_km)))
    return out


def planned_km_rows(session, user_id, since: date, until: date, races: list[dict]) -> list[tuple[date, float]]:
    """Planned runs (non-draft sessions, and planned races that are run easy) in the window."""
    from backend.models import PlannedSession
    from backend.services.daily_brief import extract_session_target

    out = []
    q = (session.query(PlannedSession).filter(PlannedSession.user_id == user_id, PlannedSession.status != "draft",
                                               PlannedSession.session_type != "rest",
                                               PlannedSession.planned_date >= since, PlannedSession.planned_date <= until))
    for r in q.all():
        try:
            km = float(extract_session_target(r.structure).get("distance_km"))
        except (TypeError, ValueError):
            continue
        out.append((r.planned_date, km))
    for r in races:
        d = rw._d(r["race_date"])
        if since <= d <= until and r.get("status") == "planned" and r.get("distance_km") and \
                r.get("planned_rpe") is not None and int(r["planned_rpe"]) <= EASY_RPE_MAX:
            out.append((d, float(r["distance_km"])))
    return out


def longest_run_in_window(session, user_id, race_date: date, races: list[dict], today: date) -> Optional[float]:
    since, until = race_date - timedelta(weeks=LONG_RUN_WEEKS), race_date - timedelta(days=1)
    done = [km for d, km in run_km_rows(session, user_id, since, min(until, today)) ]
    planned = [km for d, km in planned_km_rows(session, user_id, max(since, today + timedelta(days=1)), until, races)]
    both = done + planned
    return round(max(both), 1) if both else None


def snapshot_on(session, user_id, d: date) -> Optional[dict[str, float]]:
    from backend.models import TrainingLoadSnapshot

    row = (session.query(TrainingLoadSnapshot).filter(TrainingLoadSnapshot.user_id == user_id, TrainingLoadSnapshot.snapshot_date <= d)
           .order_by(TrainingLoadSnapshot.snapshot_date.desc()).first())
    if row is None:
        return None
    return {"date": row.snapshot_date, "ctl": float(row.ctl), "atl": float(row.atl), "tsb": float(row.tsb)}


def project_day_before(session, user_id, race_date: date, today: date) -> Optional[dict[str, float]]:
    """CTL and TSB on the day before the race: stored once it has passed, else projected from the season plan."""
    from backend.services.training_load import project_form
    from backend.services.v3_load_plan import plan_from_user

    target = race_date - timedelta(days=1)
    if target <= today:
        s = snapshot_on(session, user_id, target)
        return {"ctl": s["ctl"], "tsb": s["tsb"]} if s else None
    plan = plan_from_user(session, user_id, today=today)
    weeks = plan.get("weeks") or []
    idx = next((i for i, w in enumerate(weeks) if w["week_start"] <= target <= w["week_end"]), None)
    if idx is None:
        return None
    row = weeks[idx]
    if idx > 0:
        prev = weeks[idx - 1]
        anchor = {"ctl": prev["ctl_end_raw"], "atl": prev["atl_end"], "date": row["week_start"] - timedelta(days=1)}
    else:
        s = snapshot_on(session, user_id, today)
        if not s:
            return None
        anchor = {"ctl": s["ctl"], "atl": s["atl"], "date": s["date"]}
    n = (target - anchor["date"]).days
    if n <= 0:
        return {"ctl": anchor["ctl"], "tsb": round(anchor["ctl"] - anchor["atl"], 2)}
    out = project_form(anchor, [float(row["training_tss"]) / 7.0] * n, target)
    if out["reason"] or not out["days"]:
        return None
    last = out["days"][-1]
    return {"ctl": last["ctl"], "tsb": last["form"]}


def similar_distance(a: Optional[float], b: Optional[float]) -> bool:
    return bool(a and b and SIMILAR_DISTANCE[0] <= float(a) / float(b) <= SIMILAR_DISTANCE[1])


def reference_race(races: list[dict], race: dict) -> Optional[dict]:
    """The last finished race of a similar distance before this one."""
    rd = rw._d(race["race_date"])
    c = [r for r in races if r["id"] != race["id"] and rw._d(r["race_date"]) < rd and r.get("actual_time_seconds")
         and similar_distance(r.get("distance_km"), race.get("distance_km"))]
    return max(c, key=lambda r: rw._d(r["race_date"])) if c else None


def metrics_at(session, user_id, race: dict, races: list[dict], as_of: date, today: date) -> dict[str, Any]:
    """The numbers saved on the day before: fitness, freshness, 4-week average load, longest run, races in
    the last 8 weeks and any effort over 2 hours in the last 10 days."""
    from backend.models import Workout

    rd = rw._d(race["race_date"])
    pj = project_day_before(session, user_id, rd, today)
    snaps = snapshot_on(session, user_id, as_of)
    # 4-week average load: mean weekly TSS over the four weeks ending on the day before.
    from sqlalchemy import func
    from backend.models import TrainingLoadSnapshot

    tss = (session.query(func.coalesce(func.sum(TrainingLoadSnapshot.tss_for_day), 0))
           .filter(TrainingLoadSnapshot.user_id == user_id, TrainingLoadSnapshot.snapshot_date > as_of - timedelta(days=28),
                   TrainingLoadSnapshot.snapshot_date <= as_of).scalar())
    wk8 = rd - timedelta(weeks=8)
    recent = [{"name": r["name"], "date": rw._d(r["race_date"]).isoformat(), "distance_km": r.get("distance_km"), "priority": r["priority"]}
              for r in races if r["id"] != race["id"] and wk8 <= rw._d(r["race_date"]) < rd]
    long_eff = (session.query(Workout.duration_seconds, Workout.workout_date, Workout.name)
                .filter(Workout.user_id == user_id, Workout.hidden_at.is_(None), Workout.workout_date > rd - timedelta(days=1 + LONG_EFFORT_DAYS),
                        Workout.workout_date < rd, Workout.duration_seconds > LONG_EFFORT_SECONDS)
                .order_by(Workout.duration_seconds.desc()).first())
    return {
        "fitness": round(pj["ctl"], 1) if pj else (round(snaps["ctl"], 1) if snaps else None),
        "freshness": round(pj["tsb"], 1) if pj else (round(snaps["tsb"], 1) if snaps else None),
        "avg_load_4w": round(float(tss) / 4.0, 1),
        "longest_run_km": longest_run_in_window(session, user_id, rd, races, today),
        "races_8w": recent,
        "races_8w_count": len(recent),
        "long_effort_10d": {"seconds": int(long_eff[0]), "date": long_eff[1].isoformat(), "name": long_eff[2]} if long_eff else None,
    }


def build_readiness(session, user_id, race_obj, today: date, settings: Optional[dict] = None) -> dict[str, Any]:
    """The readiness block for GET /api/races/{id}/readiness (checks, ready count, next step, verdict)."""
    races = rw.load_races(session, user_id)
    race = rw.race_dict(race_obj)
    if settings is None:
        from backend.services.v3_load_plan import merge_v3_settings, settings_from_row
        from backend.models import RevampLoadSettings

        settings = merge_v3_settings(settings_from_row(session.get(RevampLoadSettings, user_id)))
    rd = race["race_date"]
    pj = project_day_before(session, user_id, rd, today)
    ref = reference_race(races, race)
    if ref is not None:
        s = snapshot_on(session, user_id, rw._d(ref["race_date"]) - timedelta(days=1))
        ref_ctl, ref_label = (s["ctl"] if s else None), f"{ref['name']}"
    else:
        s = snapshot_on(session, user_id, today)
        ref_ctl, ref_label = (s["ctl"] if s else None), "today"
    warns = rw.warnings_for(race, races, settings)
    out = assemble(projected_ctl=pj["ctl"] if pj else None, reference_ctl=ref_ctl, reference_label=ref_label,
                   projected_tsb=pj["tsb"] if pj else None, priority=race["priority"], planned_rpe=race["planned_rpe"],
                   longest_km=longest_run_in_window(session, user_id, rd, races, today), distance_km=race["distance_km"],
                   warnings=warns, expected_weather=getattr(race_obj, "expected_weather", None))
    out["warnings"] = warns
    out["reference_race"] = {"id": ref["id"], "name": ref["name"], "date": rw._d(ref["race_date"]).isoformat()} if ref else None
    return out
