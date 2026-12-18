"""Race list for the Performance page (revamp P4-11).

Needs-result, upcoming and completed rows. Estimates come from the same
``estimate_race_finish`` call as the hero and the projection chain
(``race_hero.build_estimate_block``), so the A race row can never disagree with
the chain final. Recording a result goes through the existing
``POST /api/races/{id}/calibrate`` flow; this module only suggests.

Run matching (suggestion only): a synced run on the race's date or one day
either side, with a distance within 5% of the race distance.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any, Optional

from backend.services.checkpoint_detector import is_run_workout
from backend.services.perf_a_race import next_a_race
from backend.services.race_finish_estimate import estimate_race_finish
from backend.services.race_hero import build_estimate_block
from backend.services.race_roles import ROLE_LABELS, race_role, recalibrates, role_target_summary
from backend.utils.log import get_logger

_log = get_logger(__name__)
_UNSET = object()

MATCH_DAY_WINDOW = 1
MATCH_DISTANCE_TOLERANCE = 0.05
UPCOMING_LIMIT = 8
COMPLETED_LIMIT = 1


def _wval(w, key):
    return w.get(key) if isinstance(w, dict) else getattr(w, key, None)


def match_run(race_date: date, race_distance_km: Optional[float], workouts: list) -> Optional[dict[str, Any]]:
    """Best synced run for a race: same local date +/- 1 day, distance within 5%.

    Closest distance wins; a tie goes to the run nearest the race date.
    Returns None when nothing qualifies (wrong day or wrong distance).
    """
    if not race_distance_km or race_distance_km <= 0:
        return None
    best = None
    best_key = None
    for w in workouts:
        wd = _wval(w, "workout_date")
        dist = _wval(w, "distance_km")
        secs = _wval(w, "duration_seconds")
        if wd is None or dist is None or secs is None or float(dist) <= 0:
            continue
        if not is_run_workout(_wval(w, "workout_type") or ""):
            continue
        day_gap = abs((wd - race_date).days)
        if day_gap > MATCH_DAY_WINDOW:
            continue
        rel = abs(float(dist) - float(race_distance_km)) / float(race_distance_km)
        if rel > MATCH_DISTANCE_TOLERANCE:
            continue
        key = (rel, day_gap)
        if best_key is None or key < best_key:
            best, best_key = w, key
    if best is None:
        return None
    return {
        "workout_id": str(_wval(best, "id")) if _wval(best, "id") is not None else None,
        "date": _wval(best, "workout_date").isoformat(),
        "distance_km": float(_wval(best, "distance_km")),
        "moving_seconds": int(_wval(best, "duration_seconds")),
        "name": _wval(best, "name"),
    }


def _gap_clock(delta_sec: int) -> str:
    from backend.services.race_finish_estimate import _fmt_hms

    return _fmt_hms(abs(int(delta_sec))) or "0:00"


def _gap_chip(delta_sec: Optional[int], *, vs_goal: bool) -> Optional[dict[str, Any]]:
    """Server-side status chip. Positive delta means faster than / under goal.

    Visible text is ``+m:ss`` (red) or ``−m:ss`` (U+2212, green). The long
    wording lives in ``title`` / ``aria_label`` so the UI does not invent it.
    """
    if delta_sec is None:
        return None
    faster = delta_sec >= 0
    clock = _gap_clock(delta_sec)
    if vs_goal:
        long = f"{clock} {'faster' if faster else 'slower'} than goal"
    else:
        long = f"{clock} {'under' if faster else 'over'} goal"
    if faster:
        text = "0:00" if delta_sec == 0 else f"\u2212{clock}"
        tone = "good"
    else:
        text = f"+{clock}"
        tone = "bad"
    return {
        "tone": tone,
        "text": text,
        "title": long,
        "aria_label": long,
        "faster": faster,
        "delta_sec": int(delta_sec),
    }


_HALF_KM = 21.0975
_FULL_KM = 42.195


def canonical_race_km(km: Optional[float]) -> Optional[float]:
    """Map stored half/full approximations onto the official distances for pace."""
    if km is None:
        return None
    k = float(km)
    if abs(k - _HALF_KM) <= 0.15 or abs(k - 21.1) <= 0.05 or abs(k - 21.0) < 1e-6:
        return _HALF_KM
    if abs(k - _FULL_KM) <= 0.3 or abs(k - 42.2) <= 0.05 or abs(k - 42.0) < 1e-6:
        return _FULL_KM
    return k


def format_race_date(d: Optional[date]) -> str:
    """Day + short month, no year: 15 Nov."""
    if d is None:
        return ""
    return f"{d.day} {d.strftime('%b')}"


def format_distance_km(km: Optional[float]) -> Optional[str]:
    if km is None:
        return None
    canon = canonical_race_km(km)
    if canon == _HALF_KM:
        return "21.1"
    if canon == _FULL_KM:
        return "42.2"
    k = float(km)
    if abs(k - round(k)) < 1e-6:
        return str(int(round(k)))
    return f"{k:g}"


def _pace(sec: Optional[int], km: Optional[float]) -> Optional[int]:
    km = canonical_race_km(km)
    if sec is None or not km:
        return None
    from backend.models import compute_goal_pace

    pace, _ = compute_goal_pace(sec, km)
    return pace


def _base(race) -> dict[str, Any]:
    role = race_role(race)
    stored = float(race.distance_km) if race.distance_km is not None else None
    distance = canonical_race_km(stored)
    goal = int(race.goal_time_seconds) if race.goal_time_seconds is not None else None
    from backend.services.race_tss_estimate import resolved_planned_rpe

    return {
        "id": str(race.id),
        "name": race.name,
        "race_date": race.race_date.isoformat(),
        "race_date_label": format_race_date(race.race_date),
        "distance_km": stored,
        "distance_label": format_distance_km(stored),
        "priority": race.priority,
        "planned_rpe": resolved_planned_rpe(race),
        "season_start": race.season_start.isoformat() if getattr(race, "season_start", None) else None,
        "target_sec": goal,
        "race_type": race.race_type,
        "role": role,
        "role_label": ROLE_LABELS[role],
        "role_target": role_target_summary(race),
        "goal_sec": goal,
        "goal_pace_seconds_per_km": _pace(goal, distance) or race.goal_pace_seconds_per_km,
    }


def _race_specific(session, user_id, race, today: date) -> dict[str, Any]:
    from backend.services.score_reader import get_race_scores

    try:
        rs = (get_race_scores(session, user_id, race, as_of=today) or {}).get("race_specific") or {}
    except Exception:
        _log.warning("race scores unavailable for %s", race.id, exc_info=True)
        rs = {}

    def chip(axis: str) -> dict[str, Any]:
        block = rs.get(axis) or {}
        return {"score": block.get("score"), "delta_28d": block.get("delta_28d")}

    return {"endurance": chip("endurance"), "speed": chip("speed")}


def debrief_by_race(session, user_id, race_ids: list) -> dict[str, dict[str, Any]]:
    """Newest linked decision per race (P4-13) — drives the Debrief chip."""
    if not race_ids:
        return {}
    from backend.models import Decision
    from backend.services.decision_lessons import parse_lessons

    rows = (
        session.query(Decision)
        .filter(Decision.user_id == user_id, Decision.race_id.in_(race_ids))
        .order_by(Decision.decided_on.desc(), Decision.created_at.desc())
        .all()
    )
    out: dict[str, dict[str, Any]] = {}
    for d in rows:
        key = str(d.race_id)
        if key not in out:
            out[key] = {
                "decision_id": str(d.id),
                "decided_on": d.decided_on.isoformat(),
                "lessons_count": len(parse_lessons(d.raw_text)),
                "link": f"/coach#decision-{d.id}",
            }
    return out


def needs_result_row(race, workouts: list) -> dict[str, Any]:
    row = _base(race)
    distance = row["distance_km"]
    suggestion = match_run(race.race_date, distance, workouts)
    linked = getattr(race, "workout_id", None)
    if linked is not None:  # #2185: the saved link is the suggestion
        w = next((x for x in workouts if _wval(x, "id") == linked), None)
        if w is not None and _wval(w, "duration_seconds"):
            suggestion = {
                "workout_id": str(linked), "date": _wval(w, "workout_date").isoformat(),
                "distance_km": float(_wval(w, "distance_km") or 0),
                "moving_seconds": int(_wval(w, "duration_seconds")), "name": _wval(w, "name"),
            }
    row["suggested_actual"] = suggestion
    row["suggestion_reason"] = None if suggestion else "No synced run matched"
    if row["role"] == "long_run":
        row["status_chip"] = {
            "tone": "warn",
            "text": "not recorded",
            "title": "not recorded",
            "aria_label": "not recorded",
            "faster": None,
            "delta_sec": None,
        }
    else:
        row["status_chip"] = None
    return row


def completed_row(race, workouts: list) -> dict[str, Any]:
    row = _base(race)
    actual = int(race.actual_time_seconds) if race.actual_time_seconds is not None else None
    run = None
    linked = getattr(race, "workout_id", None)
    if linked is not None:  # #2185: the saved link wins over the date/distance guess
        w = next((x for x in workouts if _wval(x, "id") == linked), None)
        if w is not None:
            run = {"workout_id": str(linked), "moving_seconds": _wval(w, "duration_seconds")}
        else:
            run = {"workout_id": str(linked), "moving_seconds": None}
    if run is None:
        run = match_run(race.race_date, row["distance_km"], workouts)
    gap = (row["goal_sec"] - actual) if (row["goal_sec"] is not None and actual is not None) else None
    row.update(
        chip_time_sec=actual,
        moving_time_sec=run["moving_seconds"] if run else None,
        workout_id=run["workout_id"] if run else None,
        goal_minus_actual_sec=gap,
        actual_pace_seconds_per_km=_pace(actual, row["distance_km"]),
        status_chip=_gap_chip(gap, vs_goal=False),
        status_estimate_sec=None,
    )
    from backend.services.race_tss_estimate import estimate_race_tss

    tss = estimate_race_tss(race, None, session=None)
    # Done races: logged TSS is filled when a session is available (list builder).
    row["race_tss_estimate"] = tss.get("tss")
    row["race_tss_source"] = tss.get("source")
    row["result_sec"] = actual
    row["done"] = True
    return row


def upcoming_row(session, user_id, race, today: date, target_id) -> dict[str, Any]:
    row = _base(race)
    try:
        est = estimate_race_finish(user_id, race, today=today, db=session)
        row["estimate"] = build_estimate_block(est, row["distance_km"])
    except Exception:
        _log.warning("race finish estimate failed for race %s", race.id, exc_info=True)
        row["estimate"] = {"available": False, "reason": "unavailable"}
    row["race_specific"] = _race_specific(session, user_id, race, today)
    row["is_target"] = target_id is not None and race.id == target_id
    row["recalibrates_here"] = recalibrates(race)
    row["days_to_race"] = (race.race_date - today).days
    est_block = row.get("estimate") or {}
    est_sec = est_block.get("est_sec") if est_block.get("available") else None
    if str(race.priority or "A").upper() == "C":
        est_sec = None
        row["estimate"] = {"available": False, "reason": "c_race"}
    row["status_estimate_sec"] = est_sec
    from backend.services.race_tss_estimate import estimate_race_tss

    tss = estimate_race_tss(race, est_sec, session=session)
    row["race_tss_estimate"] = tss.get("tss")
    row["race_tss_source"] = tss.get("source")
    goal = row.get("goal_sec")
    gap = (goal - est_sec) if (goal is not None and est_sec is not None) else None
    row["status_chip"] = _gap_chip(gap, vs_goal=True)
    # Positive = faster than goal. Same number Season and Home show (#2139).
    row["goal_gap_sec"] = gap
    km = canonical_race_km(row["distance_km"])
    row["goal_gap_pace_seconds_per_km"] = int(round(gap / km)) if gap is not None and km else None
    row["estimate_vs_goal"] = "faster" if gap is not None and gap >= 0 else ("slower" if gap is not None else None)
    return row


def build_race_list(
    session,
    user_id: uuid.UUID,
    today: date,
    *,
    race: Any = _UNSET,
    show_all: bool = False,
    completed_only: bool = False,
) -> dict[str, Any]:
    from backend.models import Race, Workout

    races = (
        session.query(Race)
        .filter(Race.user_id == user_id, Race.status != "abandoned")
        .order_by(Race.race_date.asc())
        .all()
    )
    needs = [r for r in races if r.status == "planned" and r.race_date < today and r.actual_time_seconds is None]
    upcoming = [r for r in races if r.status == "planned" and r.race_date >= today]
    done = [r for r in races if r.status == "done" and r.actual_time_seconds is not None]
    done_all = sorted(done, key=lambda r: r.race_date, reverse=True)
    done = done_all if show_all else done_all[:COMPLETED_LIMIT]

    need_rows_races = needs + done
    runs: list = []
    if need_rows_races:
        lo = min(r.race_date for r in need_rows_races) - timedelta(days=MATCH_DAY_WINDOW)
        hi = max(r.race_date for r in need_rows_races) + timedelta(days=MATCH_DAY_WINDOW)
        runs = (
            session.query(Workout)
            .filter(
                Workout.user_id == user_id,
                Workout.workout_date >= lo,
                Workout.workout_date <= hi,
                Workout.distance_km.isnot(None),
                Workout.duration_seconds.isnot(None),
            )
            .all()
        )

    if completed_only:
        target_id = None  # only upcoming rows read the target; they are skipped
    else:
        target = next_a_race(session, user_id, today) if race is _UNSET else race
        target_id = target.id if target is not None else None
    debriefs = debrief_by_race(session, user_id, [r.id for r in need_rows_races])
    needs_rows = [needs_result_row(r, runs) for r in needs]
    done_rows = [completed_row(r, runs) for r in done]
    for row in needs_rows + done_rows:
        row["debrief"] = debriefs.get(row["id"])
    return {
        "today": today.isoformat(),
        "needs_result": needs_rows,
        "upcoming": [
            upcoming_row(session, user_id, r, today, target_id)
            for r in ([] if completed_only else (upcoming if show_all else upcoming[:UPCOMING_LIMIT]))
        ],
        "total_upcoming": len(upcoming),
        "total_completed": len(done_all),
        "hidden_completed": max(0, len(done_all) - len(done_rows)),
        "completed": done_rows,
        "showing_all": show_all,
    }
