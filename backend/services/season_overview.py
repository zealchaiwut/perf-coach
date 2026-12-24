"""One payload for the Season tab (GET /api/v2/season/overview)."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import PlannedSession, Race, RevampLoadSettings, Workout
from backend.services.race_list import format_distance_km, format_race_date
from backend.services.race_roles import ROLE_LABELS, race_role
from backend.services.race_tss_estimate import (
    estimate_race_tss,
    if_from_planned_rpe,
    resolved_planned_rpe,
    v3_race_payload_fields,
)
from backend.services.season import current_season_index, seasons_for_user
from backend.services.v3_load_plan import (
    PHASE_LABELS,
    _live_ctl,
    merge_v3_settings,
    plan_from_user,
    settings_from_row,
    weekly_target,
)
from backend.services.week_view import week_view
from backend.services.weekly_rollup import normalize_week_start
from backend.utils.time import today_bangkok
from backend.services.race_finish_estimate import estimate_move_from_history

_MARATHON_KM = 42.195
_UI_KEY = "_ui"


def _pacing_label(plan):
    from backend.services.pacing_plan import label

    return label(plan)


def _iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d else None


def _clock(sec: Optional[int]) -> Optional[str]:
    if sec is None:
        return None
    sec = max(0, int(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def _read_ui(row: Optional[RevampLoadSettings]) -> dict[str, Any]:
    phase = row.phase if row is not None and isinstance(row.phase, dict) else {}
    ui = phase.get(_UI_KEY) if isinstance(phase.get(_UI_KEY), dict) else {}
    return {
        "show_c_race_targets": bool(ui.get("show_c_race_targets")),
        "show_completed_races": bool(ui.get("show_completed_races")),
        "goal_check_keep": dict(ui.get("goal_check_keep") or {}),
    }


def write_ui(session: Session, user_id, patch: dict[str, Any]) -> dict[str, Any]:
    row = session.get(RevampLoadSettings, user_id)
    if row is None:
        row = RevampLoadSettings(user_id=user_id, phase={})
        session.add(row)
    phase = dict(row.phase or {}) if isinstance(row.phase, dict) else {}
    ui = dict(phase.get(_UI_KEY) or {}) if isinstance(phase.get(_UI_KEY), dict) else {}
    if "show_c_race_targets" in patch:
        ui["show_c_race_targets"] = bool(patch["show_c_race_targets"])
    if "show_completed_races" in patch:
        ui["show_completed_races"] = bool(patch["show_completed_races"])
    if "goal_check_keep" in patch and isinstance(patch["goal_check_keep"], dict):
        keep = dict(ui.get("goal_check_keep") or {})
        keep.update(patch["goal_check_keep"])
        ui["goal_check_keep"] = keep
    phase[_UI_KEY] = ui
    row.phase = phase
    session.flush()
    return _read_ui(row)


def _run_as(race) -> str:
    pri = str(getattr(race, "priority", "") or "").upper()
    if pri != "C":
        return ROLE_LABELS.get(race_role(race), "Race")
    rpe = resolved_planned_rpe(race)
    if rpe <= 6:
        return "long run"
    if rpe == 7:
        return "MP finish"
    return ROLE_LABELS.get(race_role(race), "long run")


def _plan_note(race) -> str:
    pri = str(getattr(race, "priority", "") or "").upper()
    if pri == "A":
        return "peak + 3-week taper"
    if pri == "B":
        return "5-day mini-taper, recalibrates"
    if pri == "C":
        return "replaces the long run"
    return ""


def _riegel(seconds: int, from_km: float, to_km: float) -> int:
    if from_km <= 0 or to_km <= 0:
        return int(seconds)
    return int(round(seconds * ((to_km / from_km) ** 1.06)))


def _key_sessions(session: Session, user_id, week_start: date, week_races: list[dict]) -> str:
    we = week_start + timedelta(days=6)
    rows = (
        session.query(PlannedSession)
        .filter(
            PlannedSession.status != "draft",
            PlannedSession.user_id == user_id,
            PlannedSession.planned_date >= week_start,
            PlannedSession.planned_date <= we,
            PlannedSession.session_type != "rest",
        )
        .order_by(PlannedSession.planned_date.asc())
        .all()
    )
    bits = []
    for ps in rows:
        name = (ps.name or ps.session_type or "").strip()
        if name:
            bits.append(name)
        if len(bits) >= 3:
            break
    if bits:
        return " · ".join(bits)
    if week_races:
        return " · ".join(x.get("name") or "Race" for x in week_races[:2])
    return "Quality · long · 2 strength"


def _longest_run(session: Session, user_id, start: Optional[date], end: Optional[date]) -> dict[str, Any]:
    q = session.query(Workout).filter(Workout.user_id == user_id, Workout.distance_km.isnot(None))
    if start:
        q = q.filter(Workout.workout_date >= start)
    if end:
        q = q.filter(Workout.workout_date <= end)
    row = q.order_by(Workout.distance_km.desc()).first()
    if row is None or row.distance_km is None:
        return {"km": None, "date": None}
    return {"km": round(float(row.distance_km), 1), "date": _iso(row.workout_date)}


def _planned_longest_run(session: Session, user_id, start: Optional[date], end: Optional[date]) -> dict[str, Any]:
    """Longest planned (non-draft) run in the window, from planned_sessions."""
    from backend.services.daily_brief import extract_session_target

    q = session.query(PlannedSession).filter(
        PlannedSession.status != "draft",
        PlannedSession.user_id == user_id,
        PlannedSession.session_type != "rest",
    )
    if start:
        q = q.filter(PlannedSession.planned_date >= start)
    if end:
        q = q.filter(PlannedSession.planned_date <= end)
    best_km, best_d = None, None
    for r in q.all():
        km = extract_session_target(r.structure).get("distance_km")
        try:
            km = float(km)
        except (TypeError, ValueError):
            continue
        if best_km is None or km > best_km:
            best_km, best_d = km, r.planned_date
    # Planned long-run races / checkpoints count as planned long runs too.
    from backend.models import Race

    rq = session.query(Race).filter(
        Race.user_id == user_id, Race.status == "planned", Race.distance_km.isnot(None)
    )
    if start:
        rq = rq.filter(Race.race_date >= start)
    if end:
        rq = rq.filter(Race.race_date <= end)
    for r in rq.all():
        if str(getattr(r, "role", None) or "") != "long_run":
            continue
        km = float(r.distance_km)
        if best_km is None or km > best_km:
            best_km, best_d = km, r.race_date
    if best_km is None:
        return {"km": None, "date": None}
    return {"km": round(best_km, 1), "date": _iso(best_d)}


def _estimate_move(session: Session, race, today: date, est: dict[str, Any]) -> Optional[dict[str, Any]]:
    from backend.models import RacePrediction

    est_sec = est.get("est_sec")
    if est_sec is None:
        return None
    try:
        rows = (
            session.query(RacePrediction.prediction_date, RacePrediction.predicted_seconds)
            .filter(RacePrediction.race_id == race.id, RacePrediction.prediction_date < today)
            .order_by(RacePrediction.prediction_date.desc())
            .limit(14)
            .all()
        )
    except Exception:
        return None
    history = [(d, int(s)) for d, s in rows if s]
    move = estimate_move_from_history(history, int(est_sec), today)
    if not move:
        return None
    if est.get("end_score") is not None and est.get("spd_score") is not None:
        move["reason"] = "Endurance and Speed scores began informing the estimate"
    else:
        move["reason"] = "fitness inputs changed"
    return move


def _estimate_for(session: Session, race) -> dict[str, Any]:
    pri = str(getattr(race, "priority", "") or "A").upper()
    if pri == "C":
        return {}
    try:
        from backend.services.race_finish_estimate import estimate_race_finish

        est = estimate_race_finish(race.user_id, race, db=session) or {}
        if est.get("unavailable"):
            return {}
        return est
    except Exception:
        return {}


def _projection_for(
    session: Session,
    race,
    today: date,
    est: dict[str, Any],
    *,
    chart_start: Optional[date] = None,
) -> dict[str, Any]:
    pri = str(getattr(race, "priority", "") or "A").upper()
    if pri not in ("A", "B"):
        return {}
    from backend.models import RacePrediction
    from backend.services.gap_chart import chart_window_start
    from backend.services.race_calibration import backfill_race_prediction_history

    goal = int(race.goal_time_seconds) if race.goal_time_seconds else None
    now_sec = est.get("est_sec")
    band = est.get("band_sec")
    race_day = race.race_date
    x_start = chart_window_start(chart_start, today)
    target_km = float(race.distance_km) if race.distance_km else _MARATHON_KM

    def _load_series():
        rows = (
            session.query(RacePrediction)
            .filter(RacePrediction.race_id == race.id)
            .order_by(RacePrediction.prediction_date.asc())
            .all()
        )
        return [
            {
                "date": r.prediction_date.isoformat(),
                "value": int(r.predicted_seconds),
                "band": int(r.band_seconds) if r.band_seconds else None,
            }
            for r in rows
            if r.prediction_date <= today
        ]

    series = []
    try:
        series = _load_series()
        if len(series) < 2:
            backfill_race_prediction_history(
                session, race.user_id, today, race_id=race.id,
            )
            session.flush()
            series = _load_series()
    except Exception:
        series = []
    history_start = series[0]["date"] if series else None

    results = []
    try:
        sibs = (
            session.query(Race)
            .filter(
                Race.user_id == race.user_id,
                Race.status == "done",
                Race.actual_time_seconds.isnot(None),
                Race.distance_km.isnot(None),
            )
            .order_by(Race.race_date.asc())
            .all()
        )
        for sib in sibs:
            if sib.race_date < x_start or sib.race_date > race_day:
                continue
            km = float(sib.distance_km or 0)
            if km < 5:
                continue
            eq = _riegel(int(sib.actual_time_seconds), km, target_km)
            marathon_eq = _riegel(int(sib.actual_time_seconds), km, _MARATHON_KM)
            results.append(
                {
                    "date": sib.race_date.isoformat(),
                    "distance_km": km,
                    "real_time": _clock(int(sib.actual_time_seconds)),
                    "equivalent_sec": eq,
                    "marathon_sec": marathon_eq,
                    "actual_sec": int(sib.actual_time_seconds),
                }
            )
    except Exception:
        results = []
    how = {
        "endurance": est.get("end_score"),
        "speed": est.get("spd_score"),
        "blend_weight": est.get("blend_weight") or est.get("speed_weight"),
        "race_day_fitness": est.get("fitness_factor") or est.get("form_factor"),
        "model_correction": est.get("correction_factor") or est.get("correction"),
        "last_recalibration": None,
        "base_endurance_pace": est.get("base_endurance_pace"),
        "base_speed_pace": est.get("base_speed_pace"),
        "blend_pace": est.get("blend_pace"),
    }
    return {
        "race_id": str(race.id),
        "series": series,
        "forecast_sec": int(now_sec) if now_sec else None,
        "range_low_sec": int(now_sec - band) if now_sec and band else None,
        "range_high_sec": int(now_sec + band) if now_sec and band else None,
        "goal_sec": goal,
        "results": results,
        "how": how,
        "x_start": x_start.isoformat(),
        "x_end": race_day.isoformat(),
        "history_start": history_start,
    }


def _goal_check(race, est_sec: Optional[int], keep: dict, races: list, today: date) -> Optional[dict[str, Any]]:
    pri = str(getattr(race, "priority", "") or "").upper()
    if pri not in ("A", "B"):
        return None
    if getattr(race, "status", None) == "done":
        return None
    goal = int(race.goal_time_seconds) if race.goal_time_seconds else None
    if goal is None or est_sec is None:
        return None
    if est_sec <= goal * 1.02:
        return None
    kept = keep.get(str(getattr(race, "id", "") or ""))
    if kept is not None:
        try:
            if abs(int(kept) - int(est_sec)) <= 60:
                return None
        except (TypeError, ValueError):
            pass
    gap = est_sec - goal
    km = float(race.distance_km or 0)
    # Nearest minute of the estimate: a time this race can actually be run.
    suggested = int(round(est_sec / 60.0) * 60)
    weeks = max(0, (race.race_date - today).days // 7)
    pb_line = ""
    recent = None
    for sib in races:
        if sib is race:
            continue
        if getattr(sib, "status", None) != "done":
            continue
        if abs(float(sib.distance_km or 0) - km) > 2:
            continue
        if sib.actual_time_seconds:
            recent = sib
    if recent is not None:
        pb_line = f"your {format_race_date(recent.race_date)} race was about {_clock(int(recent.actual_time_seconds))}."
    c_before = None
    for sib in races:
        if str(getattr(sib, "priority", "") or "").upper() != "C":
            continue
        if race.race_date - timedelta(days=21) <= sib.race_date < race.race_date:
            c_before = sib
    reason = (
        f"Goal looks out of reach. {_clock(goal)} is {gap // 60} min under the estimate "
        f"({_clock(est_sec)}). {weeks} week{'s' if weeks != 1 else ''} can't close {_clock(gap)}."
    )
    if pb_line:
        reason += " " + pb_line
    last = f"{_clock(suggested)} is a real attempt"
    if c_before is not None:
        last += f" if {c_before.name} on {format_race_date(c_before.race_date)} stays at RPE {resolved_planned_rpe(c_before)}"
    last += "."
    return {
        "race_id": str(getattr(race, "id", "") or ""),
        "name": race.name,
        "gap_sec": gap,
        "goal_sec": goal,
        "estimate_sec": est_sec,
        "suggested_sec": suggested,
        "range_sec": 157 if km >= 20 else 60,
        "rpe": resolved_planned_rpe(race),
        "tss": estimate_race_tss(race, est_sec).get("tss"),
        "taper_note": _plan_note(race),
        "reason": reason + " " + last,
    }


_MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
_LETTERS = "MTWTFSS"


def _week_starts_through_today(weeks, today: date) -> list[date]:
    starts = []
    for w in weeks:
        ws = w["week_start"]
        ws = ws if isinstance(ws, date) else date.fromisoformat(str(ws)[:10])
        if ws <= today:
            starts.append(ws)
    return starts


def _sum_tss_by_week(rows, starts: list[date]) -> dict[str, int]:
    out = {ws.isoformat(): 0.0 for ws in starts}
    for d, tss in rows:
        key = normalize_week_start(d).isoformat()
        if key in out:
            out[key] += float(tss or 0)
    return {k: int(round(v)) for k, v in out.items()}


def _done_tss_by_week(session, user_id, weeks, today) -> dict[str, int]:
    """Completed TSS per week_start for past and current weeks (#2069)."""
    starts = _week_starts_through_today(weeks, today)
    if not starts:
        return {}
    lo, hi = min(starts), max(starts) + timedelta(days=6)
    rows = (
        session.query(Workout.workout_date, Workout.tss)
        .filter(
            Workout.user_id == user_id,
            Workout.workout_date >= lo,
            Workout.workout_date <= hi,
            Workout.tss.isnot(None),
        )
        .all()
    )
    return _sum_tss_by_week(rows, starts)


def _done_race_tss_by_week(session, user_id, weeks, today) -> dict[str, int]:
    """TSS of workouts linked to a race (Race.workout_id), per week_start.

    The link is the sprint-L owner. A workout is not treated as a race
    just because it falls on a race date.
    """
    starts = _week_starts_through_today(weeks, today)
    if not starts:
        return {}
    lo, hi = min(starts), max(starts) + timedelta(days=6)
    rows = (
        session.query(Workout.workout_date, Workout.tss)
        .join(Race, Race.workout_id == Workout.id)
        .filter(
            Race.user_id == user_id,
            Workout.user_id == user_id,
            Workout.workout_date >= lo,
            Workout.workout_date <= hi,
            Workout.tss.isnot(None),
        )
        .all()
    )
    return _sum_tss_by_week(rows, starts)


def _base_targets_by_week(session, user_id) -> dict[str, dict]:
    """{monday ISO: habit targets} for every base week (owner: base_targets), for the Season chart hover."""
    from backend.models import RevampLoadSettings
    from backend.services import base_targets as bt
    from backend.services.v3_load_plan import settings_from_row

    blocks = bt.blocks_for_user(session, user_id)
    if not blocks:
        return {}
    settings = settings_from_row(session.get(RevampLoadSettings, user_id))
    keep = (*bt.TARGET_KEYS, "kind", "week_no", "weeks_total", "label")
    out: dict[str, dict] = {}
    for b in blocks:
        for ws, t in bt.compute_block_targets(session, user_id, b, settings=settings).items():
            out[ws.isoformat()] = {k: t.get(k) for k in keep}
    return out


def _phase_label(raw) -> str:
    if not raw:
        return ""
    key = str(raw).strip()
    if key in PHASE_LABELS:
        return PHASE_LABELS[key]
    folded = key.lower().replace("-", "_").replace(" ", "_")
    if folded in PHASE_LABELS:
        return PHASE_LABELS[folded]
    return key.replace("_", " ").title()


def _span_label(ws: date, we: date) -> str:
    if ws.month == we.month:
        return f"{ws.day} – {we.day} {_MONTHS[we.month - 1]}"
    return f"{ws.day} {_MONTHS[ws.month - 1]} – {we.day} {_MONTHS[we.month - 1]}"


def _chart_int(v) -> int:
    if v is None:
        return 0
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return 0


def _chart_day(day: dict, today: date, draft_tss: int = 0) -> dict:
    """One day bar for the opened week. States come from the week_view items."""
    d = date.fromisoformat(str(day.get("date"))[:10])
    done = planned = race = 0
    missed = False
    race_open = False
    for it in day.get("items") or []:
        kind = it.get("kind")
        status = it.get("status")
        if status == "skipped":
            continue
        if kind == "race" and status != "done":
            race += _chart_int(it.get("tss") if it.get("tss") is not None else it.get("estimated_tss"))
            race_open = True
            continue
        if status == "done":
            done += _chart_int(it.get("logged_tss") if it.get("logged_tss") is not None else it.get("tss"))
            continue
        if status == "missed":
            missed = True
            planned += _chart_int(it.get("estimated_tss") if it.get("estimated_tss") is not None else it.get("tss"))
            continue
        if status == "planned":
            planned += _chart_int(it.get("estimated_tss") if it.get("estimated_tss") is not None else it.get("tss"))
    if race_open:
        state = "race"
    elif draft_tss > 0 and done == 0 and planned == 0 and d >= today:
        state = "draft"
    elif missed and done == 0 and d < today:
        state = "missed"
    elif done > 0:
        state = "done"
    elif planned > 0:
        state = "planned" if d >= today else "missed"
    else:
        state = "empty"
    return {
        "date": d.isoformat(),
        "letter": _LETTERS[d.weekday()],
        "done_tss": done,
        "planned_tss": planned,
        "race_tss": race,
        "draft_tss": draft_tss,
        "state": state,
    }


def current_week_from_view(view: dict, today: date, draft_by_day: Optional[dict] = None) -> dict:
    """This-week column. Every figure is already on the week_view payload."""
    totals = view.get("totals") or {}
    done = int(totals.get("done_tss") or 0)
    raw_target = totals.get("target_tss")
    target = int(round(float(raw_target))) if raw_target is not None else None
    planned_remaining = int(round(float(totals.get("planned_tss") or 0)))
    missed = int(round(float(totals.get("missed_tss") or 0)))
    planned_to_date = int(round(float(totals.get("planned_to_date_tss") or 0)))
    race = int(round(float(view.get("race_planned_tss") or 0)))
    ws = date.fromisoformat(str(view.get("week_start"))[:10])
    we = ws + timedelta(days=6)
    if done < planned_to_date:
        pace = "behind"
    elif done > planned_to_date:
        pace = "ahead"
    else:
        pace = "on pace"
    by_date = {str(d.get("date"))[:10]: d for d in (view.get("days") or [])}
    days = [
        _chart_day(by_date.get((ws + timedelta(days=i)).isoformat()) or {"date": (ws + timedelta(days=i)).isoformat()}, today,
                   int((draft_by_day or {}).get((ws + timedelta(days=i)).isoformat()) or 0))
        for i in range(7)
    ]
    idx = (today - ws).days
    return {
        "week_start": ws.isoformat(),
        "week_end": we.isoformat(),
        "phase": _phase_label(view.get("phase")),
        "span": _span_label(ws, we),
        "target_tss": target,
        "done_tss": done,
        "planned_remaining_tss": planned_remaining,
        "missed_tss": missed,
        "race_tss": race,
        "planned_to_date_tss": planned_to_date,
        "pace": pace,
        "pace_pct": int(round(100 * done / target)) if target else 0,
        "today_index": idx if 0 <= idx <= 6 else None,
        "draft_tss": sum(int(v) for v in (draft_by_day or {}).values()),
        "days": days,
    }


def _week_block(session: Session, user_id: uuid.UUID, ws: date, today: date) -> dict:
    """The this-week block for any week: week_view numbers plus the draft TSS per day (week_view owner)."""
    from backend.services.week_view import draft_tss_by_day

    return current_week_from_view(week_view(session, user_id, ws, today=today), today,
                                  draft_tss_by_day(session, user_id, ws, ws + timedelta(days=6), today))


STRIP_BACK, STRIP_AHEAD = 2, 4


def strip_from_overview(overview: dict, week_start: date, opened: dict) -> dict:
    """#2279 Week board strip: 2 weeks back, the viewed week opened Mon-Sun, 4 ahead. Every bar is a slice of
    the overview's own ``weeks`` (the Season chart), so the two always show the same numbers."""
    iso = week_start.isoformat()
    weeks = overview.get("weeks") or []
    idx = next((i for i, w in enumerate(weeks) if str(w.get("week_start"))[:10] == iso), None)
    if idx is None:
        idx = sum(1 for w in weeks if str(w.get("week_start"))[:10] < iso)
    lo, hi = max(0, idx - STRIP_BACK), idx + 1 + STRIP_AHEAD
    window = [w for w in weeks[lo:hi]]
    strip_weeks = [dict(w) for w in window if str(w.get("week_start"))[:10] != iso]
    strip_weeks.append({**next((w for w in window if str(w.get("week_start"))[:10] == iso), {"week_start": iso,
                        "week_end": (week_start + timedelta(days=6)).isoformat()}), "week_start": iso})
    strip_weeks.sort(key=lambda w: str(w["week_start"]))
    return {"today": overview.get("today"), "weeks": strip_weeks, "current_week": opened,
            "viewed_week": iso, "season_url": "/v2/performance?tab=season"}


def _race_warnings_out(session: Session, user_id, settings: dict[str, Any]) -> dict[str, Any]:
    """BB-4: the warnings of every upcoming race, from the one owner (race_warnings). No rule lives in JS."""
    from backend.services import race_warnings as rw

    races = rw.load_races(session, user_id)
    by = rw.all_warnings(races, settings)
    return {k: {"level": rw.worst_level(v), "warnings": v} for k, v in by.items() if v}


def _race_tss_totals(race_rows: list[dict]) -> dict[str, int]:
    """Season race TSS: real (done) vs still-estimated (upcoming), from the
    same rows the list shows — the footer key reads this, no maths in JS."""
    done = sum(int(round(r.get("tss") or 0)) for r in race_rows if r.get("done"))
    est = sum(int(round(r.get("tss") or 0)) for r in race_rows if not r.get("done"))
    return {"done": done, "estimated": est}


def build_overview(
    session: Session,
    user_id: uuid.UUID,
    *,
    today: Optional[date] = None,
) -> dict[str, Any]:
    today = today or today_bangkok()
    row = session.get(RevampLoadSettings, user_id)
    settings = settings_from_row(row)
    ui = _read_ui(row)
    seasons_raw = seasons_for_user(session, user_id, today=today, settings=settings)
    idx = current_season_index(seasons_raw, today)
    all_races = (
        session.query(Race)
        .filter(Race.user_id == user_id, Race.status != "abandoned")
        .order_by(Race.race_date.asc())
        .all()
    )
    plan = plan_from_user(session, user_id, today=today)
    applied_on = None
    if row is not None and getattr(row, "updated_at", None) is not None:
        try:
            applied_on = row.updated_at.date().isoformat()
        except Exception:
            applied_on = today.isoformat()

    def season_dict(s, i: int) -> dict[str, Any]:
        a = s.get("a_race")
        start, end = s.get("start"), s.get("end")
        days = None
        if a is not None and a.race_date >= today:
            days = (a.race_date - today).days
        rec = None
        if s.get("recovery_start") and s.get("recovery_end"):
            rec = {"start": _iso(s["recovery_start"]), "end": _iso(s["recovery_end"])}
        return {
            "index": i,
            "name": s.get("name"),
            "start": _iso(start),
            "end": _iso(end),
            "a_race_id": str(a.id) if a is not None else None,
            "a_race_name": a.name if a is not None else None,
            "recovery": rec,
            "days_to_a": days,
            "is_current": i == idx,
            "is_past": bool(end and end < today),
        }

    seasons_out = [season_dict(s, i) for i, s in enumerate(seasons_raw)]
    current = seasons_out[idx] if seasons_out else None
    prev = seasons_out[idx - 1] if idx > 0 and seasons_out else None
    window = [current, prev]
    window_ids = {s["index"] for s in window if s}

    race_rows = []
    # #2267: one calibration query for the whole list (no N+1).
    from backend.services.race_calibration import (
        based_on as _based_on,
        blend_breakdown as _blend_breakdown,
        history_fields as _history_fields,
        load_calibration_rows_by_race as _cal_by_race,
    )
    from backend.services.race_roles import recalibrates as _recalibrates

    _cals = _cal_by_race(user_id, session)
    _races_by_id = {str(r.id): r for r in all_races}
    _blend_all = _blend_breakdown(
        [c for rid, c in _cals.items() if rid in _races_by_id and _recalibrates(_races_by_id[rid])],
        None,
        today=today,
    )
    projections = []
    goal_checks = []
    keep = ui.get("goal_check_keep") or {}
    for race in all_races:
        in_window = False
        for s in seasons_raw:
            i = seasons_raw.index(s)
            if i not in window_ids:
                continue
            start, end = s.get("start"), s.get("end")
            if start and race.race_date < start:
                continue
            if end and race.race_date > end:
                continue
            in_window = True
            break
        if not in_window and seasons_raw:
            continue
        est = _estimate_for(session, race)
        est_sec = est.get("est_sec")
        fields = v3_race_payload_fields(race, status_estimate_sec=est_sec, session=session)
        km = float(race.distance_km) if race.distance_km is not None else None
        tss_src = fields.get("race_tss_source") or "estimated"
        if tss_src == "logged":
            tss_src = "real"
        elif tss_src == "estimate":
            tss_src = "estimated"
        notes = _plan_note(race)
        _extra = {}
        if fields.get("done"):
            _extra = _history_fields(race, _cals.get(str(race.id)), _blend_all)
        elif fields["priority"] == "A":
            _extra = {"based_on": _based_on(_races_by_id, _cals, km, today=today)}
        race_rows.append(
            {
                **_extra,
                "id": str(race.id),
                "name": race.name,
                "priority": fields["priority"],
                "date": race.race_date.isoformat(),
                "date_label": format_race_date(race.race_date),
                "distance_km": km,
                "distance_label": format_distance_km(km),
                "role": ROLE_LABELS.get(race_role(race), "Race"),
                "run_as": _run_as(race),
                "planned_rpe": fields["planned_rpe"],
                "pacing_plan_label": _pacing_label(getattr(race, "pacing_plan", None)),
                "if": if_from_planned_rpe(fields["planned_rpe"], km),
                "goal_time": _clock(fields.get("target_sec")),
                "goal_sec": fields.get("target_sec"),
                "estimate": _clock(fields.get("status_estimate_sec")),
                "estimate_sec": fields.get("status_estimate_sec"),
                "estimate_range_sec": est.get("band_sec"),
                "estimate_guard": est.get("guard"),
                "tss": fields.get("race_tss_estimate"),
                "tss_source": tss_src,
                "done": fields.get("done"),
                "result_time": _clock(fields.get("result_sec")),
                "result_sec": fields.get("result_sec"),
                "notes": notes,
                "season_start": race.season_start.isoformat() if getattr(race, "season_start", None) else None,
                "days": (race.race_date - today).days,
                "estimate_move": _estimate_move(session, race, today, est),
            }
        )
        if fields["priority"] in ("A", "B") and not fields.get("done"):
            starts = []
            for s in seasons_out:
                raw = s.get("start")
                if raw:
                    try:
                        starts.append(date.fromisoformat(str(raw)[:10]))
                    except ValueError:
                        pass
            earliest = min(starts) if starts else today - timedelta(weeks=12)
            proj = _projection_for(session, race, today, est, chart_start=earliest)
            if proj:
                projections.append(proj)
            gc = _goal_check(race, fields.get("status_estimate_sec"), keep, all_races, today)
            if gc:
                goal_checks.append(gc)

    plan_weeks = plan.get("weeks") or []
    done_by_week = _done_tss_by_week(session, user_id, plan_weeks, today)
    race_done_by_week = _done_race_tss_by_week(session, user_id, plan_weeks, today)
    base_by_week = _base_targets_by_week(session, user_id)  # V-3: one query per block, none per week
    weeks_out = []
    for w in plan.get("weeks") or []:
        ws = w["week_start"] if isinstance(w["week_start"], date) else date.fromisoformat(str(w["week_start"])[:10])
        owned = weekly_target(session, user_id, ws)
        training = int(round((owned or {}).get("training_tss") or w.get("training_tss") or 0))
        race_tss = int(round((owned or {}).get("race_tss") or w.get("race_tss") or 0))
        phase_key = (owned or {}).get("phase") or w.get("phase")
        race_id = None
        if w.get("races"):
            name = w["races"][0].get("name")
            for r in all_races:
                if r.name == name and normalize_week_start(r.race_date) == normalize_week_start(ws):
                    race_id = str(r.id)
                    break
        blocked = None
        if phase_key in ("blocked", "recovery") and any(
            _in_blocked(ws, settings)
        ):
            blocked = _blocked_label(ws, settings)
        weeks_out.append(
            {
                "week_start": ws.isoformat() if isinstance(ws, date) else str(ws),
                "week_end": (ws + timedelta(days=6)).isoformat() if isinstance(ws, date) else w.get("week_end"),
                "phase": PHASE_LABELS.get(str(phase_key), str(phase_key or "").replace("_", " ").title()),
                "phase_key": phase_key,
                "phase_label": (owned or {}).get("phase_label") or w.get("phase_label"),  # #2323 per-day label
                "training_tss": training,
                "race_tss": race_tss,
                "race_id": race_id,
                "ctl_projected": int(round(w.get("ctl_end") or 0)),
                "ctl_end": int(round(w.get("ctl_end") or 0)),
                "tsb_end": w.get("tsb_end"),
                "key_sessions": _key_sessions(session, user_id, ws if isinstance(ws, date) else date.fromisoformat(str(ws)[:10]), w.get("races") or []),
                "blocked_reason": blocked,
                "races": w.get("races") or [],
                "planned_km": w.get("planned_km"),
                **({"base_targets": base_by_week[ws.isoformat()]} if phase_key == "base" and ws.isoformat() in base_by_week else {}),
                "done_tss": done_by_week.get(
                    ws.isoformat() if isinstance(ws, date) else str(ws)[:10]
                ),
                "done_race_tss": race_done_by_week.get(
                    ws.isoformat() if isinstance(ws, date) else str(ws)[:10], 0
                ),
            }
        )

    current_week = _week_block(session, user_id, normalize_week_start(today), today)

    peak_ctl = None
    peak_ctl_week = None
    biggest = 0
    for w in weeks_out:
        ctl = w.get("ctl_projected") or 0
        if peak_ctl is None or ctl >= peak_ctl:
            peak_ctl = ctl
            peak_ctl_week = w["week_start"]
        tot = (w.get("training_tss") or 0) + (w.get("race_tss") or 0)
        if tot > biggest:
            biggest = tot
    longest = _longest_run(
        session,
        user_id,
        date.fromisoformat(current["start"]) if current and current.get("start") else None,
        date.fromisoformat(current["end"]) if current and current.get("end") else None,
    )
    planned_longest = _planned_longest_run(
        session,
        user_id,
        date.fromisoformat(current["start"]) if current and current.get("start") else None,
        date.fromisoformat(current["end"]) if current and current.get("end") else None,
    )
    subtitle = _subtitle(current, today, weeks_out)

    settings_out = {
        "peak_ctl": settings.get("peak_ctl"),
        "max_ramp_ctl": settings.get("max_ramp_ctl"),
        "easier_every": settings.get("easier_every"),
        "a_taper_weeks": len(settings.get("a_taper_factors") or []),
        "a_taper_steps": [int(round(float(x) * 100)) for x in (settings.get("a_taper_factors") or [])],
        "a_taper_factors": settings.get("a_taper_factors"),
        "b_mini_taper_days": settings.get("b_mini_taper_days"),
        "b_mini_taper_pct": settings.get("b_mini_taper_pct"),
        "b_mini_taper_cut": int(round(float(settings.get("b_mini_taper_pct") or 0) * 100)),
        "blocked_ranges": settings.get("blocked_ranges") or [],
        "day_roles": settings.get("day_roles"),
        "hours_available": settings.get("hours_available"),
        "strength_count": settings.get("strength_count"),
        "plyo_count": settings.get("plyo_count"),
    }

    return {
        "today": today.isoformat(),
        "subtitle": subtitle,
        "seasons": seasons_out,
        "current": current,
        "races": race_rows,
        "race_warnings": _race_warnings_out(session, user_id, settings),
        "race_tss_totals": _race_tss_totals(race_rows),
        "weeks": weeks_out,
        "current_week": current_week,
        "quality_ladders": _quality_ladders(session, user_id, today),
        "summary": {
            "peak_ctl": peak_ctl,
            "peak_ctl_week": peak_ctl_week,
            "race_day_tsb": int(round(plan.get("race_day_tsb") or 0)),
            "biggest_week": int(round(plan.get("peak_week_tss") or biggest or 0)),
            "longest_run_km": longest.get("km"),
            "longest_run_date": longest.get("date"),
            "planned_longest_km": planned_longest.get("km"),
            "planned_longest_date": planned_longest.get("date"),
            "applied_to_training_at": applied_on,
            "starting_ctl": plan.get("starting_ctl") or _live_ctl(session, user_id, today),
        },
        "settings": settings_out,
        "projections": projections,
        "goal_checks": goal_checks,
        "ui": ui,
        "plan": {
            "season_name": plan.get("season_name"),
            "season_start": plan.get("season_start"),
            "season_end": plan.get("season_end"),
            "applied_on": applied_on,
            "race_day_tsb": plan.get("race_day_tsb"),
            "peak_week_tss": plan.get("peak_week_tss"),
            "starting_ctl": plan.get("starting_ctl"),
            "settings": plan.get("settings"),
            "warnings": plan.get("warnings") or [],
        },
    }


def _in_blocked(ws: date, settings: dict[str, Any]) -> list:
    we = ws + timedelta(days=6)
    hits = []
    for item in settings.get("blocked_ranges") or []:
        if not isinstance(item, dict):
            continue
        try:
            a = date.fromisoformat(str(item.get("start") or item.get("from"))[:10])
            b = date.fromisoformat(str(item.get("end") or item.get("to"))[:10])
        except (TypeError, ValueError):
            continue
        if not (we < a or ws > b):
            hits.append(item)
    return hits


def _blocked_label(ws: date, settings: dict[str, Any]) -> Optional[str]:
    hits = _in_blocked(ws, settings)
    if not hits:
        return None
    return str(hits[0].get("label") or hits[0].get("name") or "travel").lower()


def _quality_ladders(session, user_id, today: date) -> dict[str, Any]:
    """#2283: ladder panel data from the ladder-state owner; never fails the overview."""
    try:
        from backend.services.ladder_state import season_panel
        return season_panel(session, user_id, today)
    except Exception:  # noqa: BLE001
        session.rollback()
        return {"ladders": [], "rules": ""}


def _subtitle(current: Optional[dict[str, Any]], today: date, weeks: list[dict[str, Any]]) -> str:
    day = f"{today.strftime('%A')} {today.day} {today.strftime('%B')}"
    name = (current or {}).get("name") or "Season"
    phase = ""
    for w in weeks:
        try:
            ws = date.fromisoformat(str(w["week_start"])[:10])
        except (TypeError, ValueError, KeyError):
            continue
        if ws <= today <= ws + timedelta(days=6):
            phase = w.get("phase") or ""
            break
    if phase:
        return f"{day} · {name} · {phase}"
    return f"{day} · {name}"


def _timed_section(name: str, user_id, fn):
    """#2215: log ms + query count for one live compute."""
    import logging, time
    from backend.utils import query_log

    q0 = query_log._query_count.get()
    t0 = time.perf_counter()
    try:
        return fn()
    finally:
        q1 = query_log._query_count.get()
        q = (q1 - q0) if (q0 is not None and q1 is not None) else -1
        logging.getLogger("perf_coach.timing").info(
            "live_compute section=%s user=%s ms=%.1f queries=%d", name, user_id, (time.perf_counter() - t0) * 1000, q)


def timed_build_overview(session, user_id, *, today=None):
    return _timed_section("season_overview", user_id, lambda: build_overview(session, user_id, today=today))
