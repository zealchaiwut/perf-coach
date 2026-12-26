"""One week, everywhere (#2051).

``week_view(session, user_id, week_start)`` is the single source for the days
and totals shown on Home, Training > Week, the Log calendar and /m/*.
Week = Monday..Sunday in Asia/Bangkok. Draft sessions are never included
(they live in the Training > Week draft strip until accepted).

Day states: done | missed | skipped | rest | today | upcoming.
"""
from __future__ import annotations

from backend.services.request_memo import memoized
import uuid
from datetime import date, timedelta
from typing import Any, Callable, Optional

import re
from types import SimpleNamespace

from sqlalchemy.orm import Session

from backend.db import engine
from backend.models import PlannedSession, Race, Workout
from backend.services.plan_match_payload import planned_item_status
from backend.services.session_cards import card_lines, detail_pill, kind_pill
from backend.services.weekly_rollup import normalize_week_start, session_local_date
from backend.utils.time import today_bangkok

_TERMINAL = frozenset({"done", "skipped", "missed"})


def week_bounds(d: date) -> tuple[date, date]:
    """Monday..Sunday containing ``d`` (a Bangkok calendar date)."""
    ws = d - timedelta(days=d.weekday())
    return ws, ws + timedelta(days=6)


def is_accepted(row) -> bool:
    return (getattr(row, "status", None) or "") != "draft" and (
        (getattr(row, "plan_source", None) or "") != "draft"
    )


def _tss_int(v) -> int:
    try:
        return max(0, int(round(float(v)))) if v is not None else 0
    except (TypeError, ValueError):
        return 0


def _local_date(w) -> date:
    return session_local_date(w)


def build_week_view(
    planned_rows: list,
    workouts: list,
    week_start: date,
    today: date,
    *,
    target_tss: Optional[float] = None,
    estimate_tss: Optional[Callable[[Any], Optional[float]]] = None,
    splits: Optional[dict] = None,
    logged_sets: Optional[dict] = None,
    race_cards: Optional[dict] = None,
    run_ctx: Optional[dict] = None,
) -> dict[str, Any]:
    """Pure core: no DB access. ``planned_rows`` may include drafts (dropped).

    #2112: the one week builder. Every day carries ``items`` (the ordered cards
    every surface renders), ``ghosts`` and ``sections``.
    """
    ws, we = week_bounds(week_start)
    estimate_tss = estimate_tss or (lambda r: None)
    rows = [
        r for r in planned_rows
        if is_accepted(r) and ws <= r.planned_date <= we and (r.session_type or "").lower() != "rest"
        and not is_race_row(r)  # #2112: a race is never a session card (Season owns it)
    ]
    # Rest rows are a plain label only: never missed, never listed (#2052).
    rest_dates = {
        r.planned_date for r in planned_rows
        if is_accepted(r) and (r.session_type or "").lower() == "rest" and ws <= r.planned_date <= we
    }
    wk = [w for w in workouts if ws <= _local_date(w) <= we]
    by_wid = {w.id: w for w in wk}
    matched = {r.matched_workout_id for r in rows if r.matched_workout_id}
    wsplits = splits or {}
    wsets = logged_sets or {}
    race_cards = race_cards or {}

    days: list[dict[str, Any]] = []
    done_tss = planned_tss = missed_tss = planned_to_date_tss = 0
    done_km = 0.0
    for i in range(7):
        d = ws + timedelta(days=i)
        planned_items = []
        for r in sorted((r for r in rows if r.planned_date == d), key=lambda r: str(getattr(r, "created_at", None) or "")):
            st = planned_item_status(r, today)
            w = by_wid.get(r.matched_workout_id) if r.matched_workout_id else None
            est = estimate_tss(r)
            planned_items.append(
                {
                    "id": str(r.id),
                    "date": d.isoformat(),
                    "name": getattr(r, "name", None),
                    "session_type": r.session_type,
                    "source": getattr(r, "plan_source", None) or "mine",
                    "status": st,
                    "swapped": bool(getattr(r, "match_swapped", False)),
                    "skip_reason": getattr(r, "skip_reason", None),
                    "estimated_tss": _tss_int(est) if est is not None else None,
                    "match": (
                        {"workout_id": str(w.id), "name": getattr(w, "name", None), "tss": _tss_int(w.tss)}
                        if w is not None
                        else ({"workout_id": str(r.matched_workout_id)} if r.matched_workout_id else None)
                    ),
                }
            )
            est_i = _tss_int(est) if est is not None else 0
            if st == "planned":
                planned_tss += est_i
            if st == "missed":
                missed_tss += est_i
            # What the plan expected by the end of today: that day's estimates,
            # including sessions already done or missed. Skipped rows and races
            # are not in ``rows``.
            if d <= today and st != "skipped":
                planned_to_date_tss += est_i
        done_items = []
        for w in sorted((w for w in wk if _local_date(w) == d), key=lambda w: str(getattr(w, "start_time", None) or "")):
            done_tss += _tss_int(w.tss)
            done_km += float(w.distance_km or 0)
            pid = next((p["id"] for p in planned_items if p["match"] and p["match"]["workout_id"] == str(w.id)), None)
            done_items.append(
                {
                    "workout_id": str(w.id),
                    "name": getattr(w, "name", None),
                    "workout_type": w.workout_type,
                    "tss": _tss_int(w.tss),
                    "distance_km": float(w.distance_km) if w.distance_km is not None else None,
                    "zone2_minutes": getattr(w, "zone2_minutes", None),
                    "match": {"planned_id": pid} if pid else None,
                }
            )
        cards = _day_cards(planned_items, done_items, by_wid, rows, d, today, wsplits, wsets)
        items = _day_items(d, rows, wk, by_wid, cards["cards"], race_cards.get(d.isoformat()), estimate_tss, today, run_ctx)
        outstanding = [p for p in planned_items if p["status"] == "planned"]
        if not planned_items and not done_items and d in rest_dates:
            state = "rest"  # done on a rest day => unplanned, label goes away
        elif d > today:
            state = "upcoming" if planned_items else "rest"
        elif d == today:
            if done_items and not outstanding:
                state = "done"
            elif planned_items or not done_items:
                state = "today"
            else:
                state = "done"
        else:
            if any(p["status"] == "missed" for p in planned_items):
                state = "missed"
            elif done_items or any(p["status"] == "done" for p in planned_items):
                state = "done"
            elif planned_items:
                state = "skipped"
            else:
                state = "rest"
        days.append({
            "date": d.isoformat(), "state": state, "planned": planned_items, "done": done_items,
            "cards": cards["cards"], "items": items, "rest_row": d in rest_dates, "ghosts": [], "sections": cards["sections"],
        })
    _attach_ghosts(days, rows)

    return {
        "week_start": ws.isoformat(),
        "week_end": we.isoformat(),
        "days": days,
        "totals": {
            "done_tss": done_tss,
            "planned_tss": planned_tss,
            "missed_tss": missed_tss,
            "planned_to_date_tss": planned_to_date_tss,
            "target_tss": _tss_int(target_tss) if target_tss is not None else None,
            "km": round(done_km, 1),
        },
        "today": today_item(days, today),
        "next": next_session(days, today),
    }


def _day_cards(planned_items, done_items, by_wid, rows, d, today, wsplits, wsets) -> dict[str, Any]:
    """#2098: one card per session on its own date, with state and sections.

    done card -> placed on the workout's date (not the plan's). Missed cards sit
    on the plan's date. Rest rows never get a card.
    """
    from backend.services import plan_vs_done as pvd

    cards: list[dict[str, Any]] = []
    sections: dict[str, Any] = {}
    row_by_id = {str(r.id): r for r in rows}
    for w in done_items:
        wid = w["workout_id"]
        pid = (w.get("match") or {}).get("planned_id") or next(
            (str(r.id) for r in rows if r.matched_workout_id and str(r.matched_workout_id) == str(wid)), None)
        card = {"kind": "done", "workout_id": wid, "name": w["name"], "state": "unplanned" if not pid else "done",
                "tss": w["tss"], "planned_id": pid, "percent": None, "instead_of": None, "moved_from": None}
        if pid:
            r = row_by_id[pid]
            wk = by_wid.get(r.matched_workout_id)
            dsets = wsets.get(str(wid))
            share = pvd.share_of_plan(r, wk, dsets)
            st, pct = pvd.state_for_share(share)
            card["state"] = "done" if st == "unplanned" else st  # matcher already drops <30%
            card["percent"] = pct
            if st == "partial" and getattr(r, "count_as_done", False):
                card["state"], card["percent"] = "done", None  # #2108 Count as done
            if getattr(r, "match_swapped", False):
                # A different type on the plan's day replaces it (not missed).
                card["state"], card["percent"] = "instead_of", None
                card["instead_of"] = {"planned_id": pid, "name": r.name}
            if r.planned_date != d:
                card["moved_from"] = {
                    "planned_id": pid,
                    "date": r.planned_date.isoformat(),
                    "label": pvd.day_label(r.planned_date),
                    "direction": "early" if d < r.planned_date else "late",
                    "workout_day_label": pvd.day_label(d)[:3],
                }
            if (r.session_type or "").lower() in ("strength", "plyo"):
                sections[wid] = pvd.strength_section_summaries(r, dsets or [])
            else:
                sections[wid] = pvd.run_section_summaries(r, wsplits.get(str(wid)) or [])
        cards.append(card)
    for p in planned_items:
        if p["status"] == "missed":
            cards.append({"kind": "planned", "planned_id": p["id"], "name": p["name"], "state": "missed",
                          "workout_id": None, "percent": None, "instead_of": None, "moved_from": None})
    return {"cards": cards, "sections": sections}


def _attach_ghosts(days, rows) -> None:
    """A plan counted from another day keeps a ghost on its own date: done Wed ->."""
    from backend.services.plan_vs_done import day_label

    by_date = {d["date"]: d for d in days}
    for d in days:
        for c in d["cards"]:
            mf = c.get("moved_from")
            if mf and mf["date"] in by_date and mf["date"] != d["date"]:
                by_date[mf["date"]]["ghosts"].append({
                    "planned_id": mf["planned_id"], "done_date": d["date"],
                    "label": f"done {mf.get('workout_day_label') or day_label(date.fromisoformat(d['date']))[:3]} \u21b6",
                    "workout_id": c["workout_id"],
                })


def next_session(days: list[dict[str, Any]], today: date) -> Optional[dict[str, Any]]:
    """First planned item from today onward not done/skipped/missed. Never a past day."""
    iso = today.isoformat()
    for day in days:
        if day["date"] < iso:
            continue
        for p in day["planned"]:
            if p["status"] not in _TERMINAL:
                return p
    return None


def today_item(days: list[dict[str, Any]], today: date) -> Optional[dict[str, Any]]:
    """Today's planned item, or the done one that replaced it (state done)."""
    day = next((d for d in days if d["date"] == today.isoformat()), None)
    if day is None:
        return None
    for p in day["planned"]:
        if p["status"] == "done":
            return {**p, "state": "done"}
    for p in day["planned"]:
        if p["status"] != "skipped":
            return {**p, "state": p["status"]}
    if day["done"]:
        return {**day["done"][0], "state": "done"}
    return None


def next_session_for(session, user_id, today: date) -> Optional[dict[str, Any]]:
    """Next session looking past this week (e.g. Sunday evening -> Monday)."""
    ws, _ = week_bounds(today)
    for k in (0, 1):
        nxt = week_view(session, user_id, ws + timedelta(days=7 * k), today=today)["next"]
        if nxt:
            return nxt
    return None

_RUN_RE = re.compile(r"^run(ning)?$|^race$|^(bike|ride|cycl)", re.IGNORECASE)
_STRENGTH_RE = re.compile(r"^(lift|strength|wod|crossfit|plyo)", re.IGNORECASE)
_DONE_PLANNED = frozenset({"done_auto", "done_manual"})
_MISSED = frozenset({"missed", "missed_auto", "missed_manual", "needs_review"})


def _is_race_workout(workout: Any) -> bool:
    wt = (getattr(workout, "workout_type", None) or "").lower()
    rs = (getattr(workout, "run_subtype", None) or "").lower()
    return rs == "race" or "race" in wt


def _tss_bucket(workout_type: Optional[str], *, distance_km) -> str:
    wt = (workout_type or "").strip()
    if _RUN_RE.match(wt):
        return "run"
    if _STRENGTH_RE.match(wt):
        return "strength"
    if distance_km is not None and float(distance_km or 0) > 0:
        return "run"
    return "support"

def _remaining_planned_row(p: Any, week_start: date, week_end: date, today: Optional[date] = None) -> bool:
    """#2133: True only for a row the board shows as a planned card from today on."""
    if p.planned_date < week_start or p.planned_date > week_end:
        return False
    if not is_accepted(p):
        return False  # drafts live in the draft strip, not in Still ahead
    if getattr(p, "matched_workout_id", None) is not None:
        return False
    if p.session_type in ("mobility", "rest"):
        return False
    if is_race_row(p):
        return False  # #2113: a race is never planned training (Season owns its TSS)
    if today is not None and planned_item_status(p, today) != "planned":
        return False  # done / missed / skipped / past-dated rows have no planned card
    return True


def _estimate_planned_tss_remaining(
    session: Session,
    user_id: uuid.UUID,
    week_start: date,
    week_end: date,
    today: date,
    *,
    planned_rows: Optional[list] = None,
    baseline: Optional[dict[str, Any]] = None,
) -> float:
    from backend.services.training_load import (
        estimate_historical_pace_and_tss,
        estimate_planned_session_metrics,
    )

    if baseline is None:
        baseline = estimate_historical_pace_and_tss(str(user_id), session)
    if planned_rows is None:
        rows = (
            session.query(PlannedSession)
            .filter(
                PlannedSession.status != "draft",
                PlannedSession.user_id == user_id,
                PlannedSession.planned_date >= week_start,
                PlannedSession.planned_date <= week_end,
                PlannedSession.matched_workout_id.is_(None),
                PlannedSession.status.notin_(("missed", "skipped")),
                PlannedSession.session_type != "mobility",
            )
            .all()
        )
        rows = [p for p in rows if not is_race_row(p)]
    else:
        rows = [p for p in planned_rows if _remaining_planned_row(p, week_start, week_end, today)]
    total = 0.0
    for p in rows:
        if p.planned_date < today:
            continue
        est = estimate_planned_session_metrics(baseline, p.session_type, p.structure)
        if est.get("estimated_tss"):
            total += float(est["estimated_tss"])
    return round(total, 2)

def _target_or_chronic(plan_target: Any, chronic: Any) -> Any:
    """Training target from load_plan_weeks only. No chronic / 288 fallback."""
    return plan_target

def _assemble_week(
    *,
    ws: date,
    we: date,
    today: date,
    workouts: list,
    planned_rows: list,
    planned_tss_training: float,
    race_items: list[dict[str, Any]],
    target_tss_val: Any,
    phase_label: Any,
    phase_text: Any = None,
) -> dict[str, Any]:
    in_week = [w for w in workouts if ws <= session_local_date(w) <= we]
    tss_total = 0.0
    tss_run = 0.0
    tss_strength = 0.0
    tss_support_other = 0.0
    tss_race = 0.0
    distance_km = 0.0
    duration_seconds = 0.0

    for w in in_week:
        val = float(w.tss) if w.tss is not None else None
        if val is not None:
            tss_total += val
            bucket = _tss_bucket(w.workout_type, distance_km=w.distance_km)
            if bucket == "run":
                tss_run += val
            elif bucket == "strength":
                tss_strength += val
            else:
                tss_support_other += val
            if _is_race_workout(w):
                tss_race += val
        if w.distance_km is not None:
            distance_km += float(w.distance_km)
        if w.duration_seconds is not None:
            duration_seconds += float(w.duration_seconds)

    week_planned = [p for p in planned_rows if ws <= p.planned_date <= we]
    counts = {"done": len(in_week), "planned": 0, "missed": 0, "skipped": 0}
    for p in week_planned:
        st = (p.status or "").lower()
        if st == "planned":
            counts["planned"] += 1
        elif st == "skipped":
            counts["skipped"] += 1
        elif st in _MISSED:
            counts["missed"] += 1
        elif st in _DONE_PLANNED:
            pass

    race_planned_tss = sum(int(r["tss"] or 0) for r in race_items if r.get("tss") is not None)
    planned_tss = round(planned_tss_training, 2)  # #2113: planned training only; race is race_planned_tss
    runs = sum(1 for w in in_week if _tss_bucket(w.workout_type, distance_km=w.distance_km) == "run")
    strength = sum(
        1 for w in in_week if _tss_bucket(w.workout_type, distance_km=w.distance_km) == "strength"
    )
    partial = ws <= today <= we
    return {
        "week_start": ws.isoformat(),
        "week_end": we.isoformat(),
        "tss_total": round(tss_total, 2),
        "tss_run": round(tss_run, 2),
        "tss_strength": round(tss_strength, 2),
        "tss_support_other": round(tss_support_other, 2),
        "tss_race": round(tss_race, 2),
        "distance_km": round(distance_km, 2),
        "hours": round(duration_seconds / 3600.0, 2) if duration_seconds else 0.0,
        "session_count": len(in_week),
        "runs": runs,
        "strength": strength,
        "counts": counts,
        "planned_tss": planned_tss,
        "planned_tss_training": planned_tss_training,
        "race_planned_tss": race_planned_tss,
        "race_items": race_items,
        "target_tss": round(float(target_tss_val), 1) if target_tss_val is not None else None,
        "phase": phase_label,
        "phase_label": phase_text or phase_label,
        "partial": partial,
        "tss_delta_prev": None,
    }


def _attach_tss_delta_prev(weeks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Set tss_delta_prev vs the previous row in ``weeks`` (range order)."""
    prev_tss = None
    for week in weeks:
        if prev_tss is None:
            week["tss_delta_prev"] = None
        else:
            week["tss_delta_prev"] = round(float(week.get("tss_total") or 0) - prev_tss, 2)
        prev_tss = float(week.get("tss_total") or 0)
    return weeks




def week_views(
    user_id: uuid.UUID | str,
    from_week: date,
    to_week: date,
    *,
    session: Optional[Session] = None,
    today: Optional[date] = None,
    plan_ctx: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """Inclusive range of Monday week starts, one dict per week (#2051).

    Each dict carries the week_view day/total fields plus the volume breakdown
    (tss_run, planned_tss, race_items, phase, ...). One query per table.
    """
    start = normalize_week_start(from_week)
    end = normalize_week_start(to_week)
    if start > end:
        start, end = end, start
    today = today or today_bangkok()
    mondays: list[date] = []
    ws = start
    while ws <= end:
        mondays.append(ws)
        ws += timedelta(weeks=1)
    we_last = end + timedelta(days=6)
    uid = uuid.UUID(str(user_id))
    own = session is None
    if own:
        session = Session(engine)
    try:
        lookback = today - timedelta(days=90)
        buffer_start = min(start - timedelta(days=1), lookback)
        buffer_end = we_last + timedelta(days=1)
        workouts = (
            session.query(Workout)
            .filter(
                Workout.user_id == uid,
                Workout.workout_date >= buffer_start,
                Workout.workout_date <= buffer_end,
            )
            .all()
        )
        planned_rows = (
            session.query(PlannedSession)
            .filter(
                PlannedSession.status != "draft",
                PlannedSession.user_id == uid,
                PlannedSession.planned_date >= start,
                PlannedSession.planned_date <= we_last,
            )
            .all()
        )
        from backend.models import LoadPlanWeekSnapshot, Race
        from backend.services.race_day_tss import race_week_payload
        from backend.services.training_load import estimate_historical_pace_and_tss

        races = (
            session.query(Race)
            .filter(
                Race.user_id == uid,
                Race.status.in_(("planned", "done")),
            )
            .order_by(Race.race_date)
            .all()
        )
        baseline = estimate_historical_pace_and_tss(str(uid), session, workouts=workouts)

        chronic = None if plan_ctx is None else plan_ctx.get("chronic_baseline")
        ctx = plan_ctx
        settings = None if plan_ctx is None else plan_ctx.get("settings")
        snap_map: dict[date, Any] = {}
        current_ws = normalize_week_start(today)
        has_race = bool(ctx and ctx.get("race"))
        try:
            from backend.services.revamp_load_plan import (
                chronic_weekly_tss,
                week_target_and_phase,
            )

            if ctx is None:
                from backend.services.revamp_plan_settings import (
                    get_row,
                    merged_phase_settings,
                    resolve_a_race,
                    resolve_block_start,
                )

                chronic = chronic_weekly_tss(session, uid, today)
                row = get_row(session, uid)
                a_race_id = getattr(row, "a_race_id", None) if row is not None else None
                race = resolve_a_race(session, uid, today, a_race_id=a_race_id)
                settings = merged_phase_settings(row)
                if race is not None:
                    block_start = resolve_block_start(
                        race.race_date,
                        settings,
                        block_start_override=getattr(row, "block_start", None) if row else None,
                    )
                    ctx = {
                        "race": race,
                        "block_start": block_start,
                        "settings": settings,
                        "chronic_baseline": chronic,
                        "row": row,
                    }
            elif chronic is None:
                chronic = chronic_weekly_tss(session, uid, today)
            has_race = bool(ctx and ctx.get("race"))
            if has_race:
                snaps = (
                    session.query(LoadPlanWeekSnapshot)
                    .filter(
                        LoadPlanWeekSnapshot.user_id == uid,
                        LoadPlanWeekSnapshot.week_start.in_(mondays),
                    )
                    .all()
                )
                snap_map = {s.week_start: s for s in snaps}
                settings = settings or ctx.get("settings")
                if chronic is None:
                    chronic = ctx.get("chronic_baseline")
        except Exception:
            ctx = None
            has_race = False

        from backend.models import LoadPlanWeek

        try:
            applied_map = {
                r.week_start: r
                for r in session.query(LoadPlanWeek)
                .filter(LoadPlanWeek.user_id == uid, LoadPlanWeek.week_start.in_(mondays))
                .all()
            }
        except Exception:  # no applied plan table (e.g. bare test DB): no targets
            applied_map = {}
        out: list[dict[str, Any]] = []
        for week_monday in mondays:
            week_end = week_monday + timedelta(days=6)
            planned_tss_training = _estimate_planned_tss_remaining(
                session,
                uid,
                week_monday,
                week_end,
                today,
                planned_rows=planned_rows,
                baseline=baseline,
            )
            race_items = race_week_payload(
                session,
                uid,
                week_monday,
                week_end,
                races=races,
                workouts=workouts,
                allow_finish_estimate=True,  # #2113: same estimate as the card and Season
            )
            # #2252: one owner — the applied LoadPlanWeek (v3_load_plan.weekly_target shape).
            applied = applied_map.get(week_monday)
            target_tss_val = None if applied is None else int(round(float(applied.training_tss)))
            phase_label = None if applied is None else applied.phase
            phase_text = None if applied is None else (applied.phase_label or applied.phase)
            target_tss_val = _target_or_chronic(target_tss_val, chronic)
            out.append(
                _assemble_week(
                    ws=week_monday,
                    we=week_end,
                    today=today,
                    workouts=workouts,
                    planned_rows=planned_rows,
                    planned_tss_training=planned_tss_training,
                    race_items=race_items,
                    target_tss_val=target_tss_val,
                    phase_label=phase_label,
                    phase_text=phase_text,
                )
            )
        return _attach_tss_delta_prev(_with_view(out, planned_rows, workouts, today, baseline, session=session, races=races, uid=uid))
    finally:
        if own:
            session.close()



def _load_detail(session, planned_rows, workouts):
    """Laps and logged strength sets for workouts matched to a plan (#2098)."""
    import json
    if session is None:
        return {}, {}
    ids = [r.matched_workout_id for r in planned_rows if getattr(r, "matched_workout_id", None)]
    if not ids:
        return {}, {}
    from backend.models import WorkoutExercise, WorkoutSplit
    splits: dict[str, list] = {}
    for sp in session.query(WorkoutSplit).filter(WorkoutSplit.workout_id.in_(ids)).all():
        splits.setdefault(str(sp.workout_id), []).append(sp)
    sets: dict[str, list] = {}
    for ex in (session.query(WorkoutExercise).filter(WorkoutExercise.workout_id.in_(ids))
               .order_by(WorkoutExercise.display_order).all()):
        parsed = None
        if ex.sets_json:
            try:
                parsed = json.loads(ex.sets_json)
            except ValueError:
                parsed = None
        if isinstance(parsed, list):
            for st in parsed:
                if isinstance(st, dict):
                    sets.setdefault(str(ex.workout_id), []).append(
                        {"reps": st.get("reps", st.get("done_reps")), "kg": st.get("kg", st.get("done_kg"))})
        else:
            for _ in range(int(ex.sets or 0)):
                sets.setdefault(str(ex.workout_id), []).append({"reps": ex.reps, "kg": ex.weight_kg})
    return splits, sets


def _with_view(weeks, planned_rows, workouts, today, baseline=None, session=None, races=None, uid=None):
    """Merge the day/total view into each assembled week (done TSS = view's)."""
    from backend.services.training_load import estimate_planned_session_metrics

    def _est(r):
        if baseline is None:
            return None
        return estimate_planned_session_metrics(baseline, r.session_type, r.structure).get("estimated_tss")

    splits, logged_sets = _load_detail(session, planned_rows, workouts)
    from backend.services import run_derive
    run_ctx = run_derive.load_ctx(session, uid) if session is not None and uid is not None else None
    for wk in weeks:
        ws = date.fromisoformat(wk["week_start"])
        v = build_week_view(
            planned_rows, workouts, ws, today, target_tss=wk.get("target_tss"), estimate_tss=_est,
            splits=splits, logged_sets=logged_sets, run_ctx=run_ctx,
            race_cards=race_cards_for(session, None, races or [], ws, ws + timedelta(days=6)) if session is not None else None,
        )
        v["totals"]["planned_tss"] = _tss_int(wk.get("planned_tss"))
        wk.update(days=v["days"], totals=v["totals"], today=v["today"], next=v["next"])
        wk["day_states"] = {d["date"]: d["state"] for d in v["days"]}
        wk["tss_total"] = v["totals"]["done_tss"]
    return weeks


@memoized("week_view")
def week_view(session, user_id, week_start: date, *, today: Optional[date] = None) -> dict[str, Any]:
    """The one week builder: Mon-Sun Bangkok, accepted plan only (#2051)."""
    ws, _ = week_bounds(week_start)
    return week_views(user_id, ws, ws, session=session, today=today)[0]


# --- #2112: the one card builder ------------------------------------------------
_SUBTYPE_LABEL = {"interval": "Intervals", "tempo": "Tempo", "longrun": "Long", "easy": "Easy", "race": "Race"}
_SUBTYPE_ALIAS = {"intervals": "interval", "long": "longrun", "long_run": "longrun", "long-run": "longrun",
                  "threshold": "tempo", "recovery": "easy"}
_DONE_STATES = frozenset({"done", "partial", "instead_of", "unplanned"})


def canon_subtype(v) -> Optional[str]:
    s = str(v or "").strip().lower()
    s = _SUBTYPE_ALIAS.get(s, s)
    return s if s in _SUBTYPE_LABEL else None


def infer_run_subtype(w) -> str:
    """Reviewed run_subtype wins; otherwise infer from the name (never from the plan)."""
    sub = canon_subtype(getattr(w, "run_subtype", None))
    if sub:
        return sub
    n = (getattr(w, "name", None) or "").lower()
    if "race" in (getattr(w, "workout_type", None) or "").lower():
        return "race"
    if re.search(r"interval|repeat|vo2|fartlek|\d\s*[x×]\s*\d", n):
        return "interval"
    if re.search(r"tempo|threshold", n):
        return "tempo"
    if "long" in n:
        return "longrun"
    return "easy"


def type_label(kind: str, subtype: Optional[str]) -> str:
    kind = (kind or "").lower()
    if kind == "race":
        return "Race"
    if kind in ("strength", "support"):
        return "Strength"
    if kind == "plyo":
        return "Plyo"
    if kind == "mobility":
        return "Mobility"
    return _SUBTYPE_LABEL.get(subtype or "", "Easy")


def is_race_row(r) -> bool:
    struct = r.structure if isinstance(getattr(r, "structure", None), dict) else {}
    return bool(
        struct.get("race") or canon_subtype(struct.get("run_subtype")) == "race"
        or (getattr(r, "session_type", None) or "").lower() == "race"
    )


def _activity_sources(w) -> list[str]:
    out = []
    if getattr(w, "strava_activity_pk", None) is not None:
        out.append("strava")
    if getattr(w, "stryd_activity_pk", None) is not None:
        out.append("stryd")
    if not out:
        src = (getattr(w, "source", None) or "").lower()
        if src in __import__("backend.services.source_registry", fromlist=["x"]).synced_keys():
            out.append(src)
    return out


def _skip_label(reason):
    from backend.services.training_month import skip_label

    return skip_label(reason)


def _planned_kind(session_type: Optional[str]) -> str:
    st = (session_type or "").lower()
    if st in ("run", "rest"):
        return st
    return st if st in ("strength", "mobility", "plyo") else "support"


def _workout_kind(w) -> str:
    from backend.services.plan_match_payload import session_kind_for_workout

    for attr in ("run_subtype", "distance_km"):
        if not hasattr(w, attr):
            w = SimpleNamespace(workout_type=getattr(w, "workout_type", None), run_subtype=None, distance_km=None)
            break
    k = session_kind_for_workout(w)
    return "run" if k == "quality_run" else k


def _activity_subtitle(race_card, w):
    from backend.services.revamp_home import activity_name_if_different

    return activity_name_if_different((race_card or {}).get("name"), getattr(w, "name", None))


def _result_label(race_card) -> Optional[str]:
    """#2185: "2:26:00 (est 2:20:00)" for a linked race; the one formatter all surfaces read."""
    from backend.services.revamp_home import format_duration_hms

    res = (race_card or {}).get("result_seconds")
    if not res:
        return None
    est = (race_card or {}).get("estimate_seconds")
    out = format_duration_hms(int(res))
    return f"{out} (est {format_duration_hms(int(est))})" if est and out else out


def _review_state_for(w, is_linked, race_card) -> dict[str, Any]:
    from backend.services.race_roles import review_state

    stub = SimpleNamespace(planned_rpe=(race_card or {}).get("planned_rpe")) if is_linked else None
    return review_state(w, stub)


def _plan_source(r) -> str:
    ps = (getattr(r, "plan_source", None) or "user").strip().lower()
    return ps if ps in ("coach", "support", "user", "draft", "mine") else "support"


def _race_card(rc: dict) -> dict[str, Any]:
    return {**rc}


def _day_items(d, rows, wk, by_wid, cards, race_card, estimate_tss, today, run_ctx=None) -> list[dict[str, Any]]:
    """Every card on day ``d``, in render order: done, planned/missed/skipped, race."""
    from backend.services.plan_vs_done import day_label  # noqa: F401  (label shape lives there)

    iso = d.isoformat()
    row_by_id = {str(r.id): r for r in rows}
    items: list[dict[str, Any]] = []
    card_by_wid = {c["workout_id"]: c for c in cards if c.get("workout_id")}
    race_day = race_card is not None
    linked_wid = (race_card or {}).get("workout_id")  # #2185: saved race link
    for w in sorted((w for w in wk if _local_date(w) == d), key=lambda w: str(getattr(w, "start_time", None) or "")):
        wid = str(w.id)
        kind = _workout_kind(w)
        is_linked = bool(linked_wid) and wid == linked_wid
        if is_linked:
            kind = "race"
        elif kind == "race" and race_day:
            continue  # the Season race card is the only race card
        c = card_by_wid.get(wid) or {}
        r = row_by_id.get(c.get("planned_id") or "")
        sub = infer_run_subtype(w) if kind in ("run", "race") else None
        if kind == "race":
            sub = "race"
        srcs = _activity_sources(w)
        tss = _tss_int(w.tss) if w.tss is not None else None
        items.append({
            "id": wid, "date": iso, "planned_date": iso, "kind": kind, "session_type": w.workout_type,
            "run_subtype": sub, "type_label": type_label(kind, sub),
            "kind_label": kind_pill(kind), "detail_label": detail_pill({}, kind, type_label(kind, sub)),
            "name": (race_card["name"] if is_linked else getattr(w, "name", None) or "Session"), "status": "done",
            "subtitle": (_activity_subtitle(race_card, w) if is_linked else None),
            "review": _review_state_for(w, is_linked, race_card),
            "race_id": race_card.get("race_id") if is_linked else None,
            "result_seconds": race_card.get("result_seconds") if is_linked else None,
            "result_label": _result_label(race_card) if is_linked else None,
            "estimate_seconds": race_card.get("estimate_seconds") if is_linked else None,
            "state": c.get("state") or "unplanned", "percent": c.get("percent"),
            "workout_id": wid, "planned_id": c.get("planned_id"),
            "unplanned": not c.get("planned_id"), "replaced": c.get("state") == "instead_of",
            "plan_name": (r.name or (r.session_type or "").replace("_", " ").title()) if r is not None else None,
            "plan_source": _plan_source(r) if r is not None else "logged",
            "source": srcs[0] if srcs else "logged", "sources": srcs, "workout_source": srcs[0] if srcs else None,
            "moved_from": c.get("moved_from"), "instead_of": c.get("instead_of"),
            "tss": tss, "logged_tss": tss, "estimated_tss": tss,
            "session_effort": getattr(w, "session_effort", None),
            "duration_min": max(1, int(round(w.duration_seconds / 60.0))) if getattr(w, "duration_seconds", None) else None,
            "distance_km": float(w.distance_km) if w.distance_km is not None else None,
            "notes": getattr(w, "remarks", None), "skip_reason": None, "skip_label": None,
            "start_time": w.start_time.isoformat() if getattr(w, "start_time", None) is not None else None,
        })
    for r in sorted((r for r in rows if r.planned_date == d and not is_race_row(r)),
                    key=lambda r: str(getattr(r, "created_at", None) or "")):
        st = planned_item_status(r, today)
        if st in ("done", "rest"):
            continue  # done -> its workout card; rest is a label
        struct = r.structure if isinstance(getattr(r, "structure", None), dict) else {}
        kind = _planned_kind(r.session_type)
        sub = canon_subtype(struct.get("run_subtype")) if kind == "run" else None
        est = estimate_tss(r)
        skipped = st == "skipped"
        reason = getattr(r, "skip_reason", None) if skipped else None
        dist = struct.get("distance_km")
        items.append({
            "id": str(r.id), "date": iso, "planned_date": iso, "kind": kind, "session_type": r.session_type,
            "run_subtype": sub, "type_label": type_label(kind, sub),
            "kind_label": kind_pill(kind),
            "detail_label": detail_pill(getattr(r, "session_v2", None) or struct, kind, type_label(kind, sub)),
            "name": r.name or (r.session_type or "").replace("_", " ").title(), "status": st, "state": st,
            "percent": None, "workout_id": None, "planned_id": str(r.id), "unplanned": False, "replaced": False,
            "plan_name": None, "plan_source": _plan_source(r), "source": _plan_source(r), "sources": [],
            "workout_source": None, "moved_from": None, "instead_of": None,
            "tss": None if skipped else (_tss_int(est) if est is not None else None),
            "logged_tss": None, "estimated_tss": None if skipped else (_tss_int(est) if est is not None else None),
            "duration_min": struct.get("duration_minutes"),
            "distance_km": _run_km(getattr(r, "session_v2", None), run_ctx, dist),
            "notes": getattr(r, "notes", None), "skip_reason": reason,
            "skip_label": _skip_label(reason) if skipped else None,
            **card_lines(getattr(r, "session_v2", None) or struct, kind, run_ctx),
        })
    if race_card is not None and not linked_wid:
        items.append(dict(race_card))  # linked race: the done card replaces it
    return items


def race_cards_for(session, user_id, races, ws: date, we: date) -> dict[str, dict[str, Any]]:
    """Season races in [ws, we] as the one race card per day (priority from Race)."""
    from backend.services.race_day_tss import race_estimate

    out: dict[str, dict[str, Any]] = {}
    for r in races:
        if not (ws <= r.race_date <= we):
            continue
        try:
            est = race_estimate(session, r) or {}
        except Exception:
            est = {}
        tss = est.get("tss")
        tss = max(0, int(round(float(tss)))) if tss else None
        dur = est.get("duration_minutes")  # #2113: from the finish time, never from TSS
        dur = round(float(dur)) if dur else None
        iso = r.race_date.isoformat()
        linked = getattr(r, "workout_id", None)
        est_min = est.get("duration_minutes")
        out[iso] = {
            "workout_id": str(linked) if linked else None,
            "result_seconds": r.actual_time_seconds if linked else None,
            "estimate_seconds": int(round(float(est_min) * 60)) if (linked and est_min) else None,
            "planned_rpe": getattr(r, "planned_rpe", None), "id": f"race-{r.id}", "date": iso, "planned_date": iso, "session_type": "run", "kind": "race",
            "run_subtype": "race", "type_label": "Race", "plan_source": "race", "source": "season",
            "sources": ["season"], "name": r.name, "status": "planned", "state": "race",
            "priority": str(getattr(r, "priority", None) or "C").upper(), "estimated_tss": tss, "tss": tss,
            "logged_tss": None, "distance_km": float(r.distance_km) if r.distance_km is not None else None,
            "duration_min": dur, "planned_id": None, "race_id": str(r.id), "fixed": True,
            "percent": None, "unplanned": False, "replaced": False, "plan_name": None, "moved_from": None,
        }
    return out


def _run_km(v2, run_ctx, dist):
    """#2348 Km of a planned / draft run from the one pace owner (run_derive); the stored km only as fallback."""
    if run_ctx is not None and isinstance(v2, dict) and v2.get("kind") == "run":
        from backend.services import run_derive
        km = (run_derive.derive_session(v2, run_ctx) or {}).get("km")
        if km is not None:
            return float(km)
    return float(dist) if dist is not None else None


def _draft_item(session, r, today, run_ctx=None) -> dict[str, Any]:
    from backend.services.plan_match_payload import planned_tss_estimate

    struct = r.structure if isinstance(getattr(r, "structure", None), dict) else {}
    kind = _planned_kind(r.session_type)
    sub = canon_subtype(struct.get("run_subtype")) if kind == "run" else None
    iso = r.planned_date.isoformat()
    est = planned_tss_estimate(session, r)
    dist = struct.get("distance_km")
    return {
        "id": str(r.id), "date": iso, "planned_date": iso, "kind": kind, "session_type": r.session_type,
        "run_subtype": sub, "type_label": type_label(kind, sub),
        "name": r.name or (r.session_type or "").replace("_", " ").title(), "status": "draft", "state": "draft",
        "percent": None, "workout_id": None, "planned_id": str(r.id), "unplanned": False, "replaced": False,
        "plan_name": None, "plan_source": _plan_source(r), "source": _plan_source(r), "sources": [],
        "workout_source": None, "moved_from": None, "instead_of": None, "tss": est, "logged_tss": None,
        "estimated_tss": est, "duration_min": struct.get("duration_minutes"),
        "distance_km": _run_km(getattr(r, "session_v2", None), run_ctx, dist), "notes": getattr(r, "notes", None),
        "skip_reason": None, "skip_label": None,
        **card_lines(getattr(r, "session_v2", None) or struct, kind, run_ctx),
    }


def draft_tss_by_day(session, user_id, ws: date, we: date, today: Optional[date] = None) -> dict[str, int]:
    """Draft TSS per ISO day for [ws, we]: the one owner the Season strip reads (one baseline lookup, no loop queries)."""
    from backend.services.plan_match_payload import planned_tss_estimates
    from backend.services.revamp_week_board import draft_allowed, draft_rows_for_week

    today = today or today_bangkok()
    rows = [r for r in draft_rows_for_week(session, user_id, ws, we) if draft_allowed(r, today)]
    est = planned_tss_estimates(session, rows) if rows else {}
    out: dict[str, int] = {}
    for r in rows:
        k = r.planned_date.isoformat()
        out[k] = out.get(k, 0) + int(round(float(est.get(str(r.id)) or 0)))
    return out


def week_km_totals(items: list[dict[str, Any]], drafts: list[dict[str, Any]]) -> dict[str, float]:
    """Week km owner: done (logged workouts), planned (open plan rows), draft."""
    def _km(its):
        return round(sum(float(i.get("distance_km") or 0) for i in its), 1)

    return {
        "done": _km(i for i in items if i.get("workout_id")),
        "planned": _km(i for i in items if not i.get("workout_id") and i.get("status") == "planned"
                       and i.get("kind") != "race"),
        "draft": _km(drafts),
    }


def _week_intensity(session, user_id, ws: date, days: list, draft_rows: list) -> Optional[dict[str, Any]]:
    """S-4: {z1, z2, z3, target, ok} for the week's runs (drafts carry their own mix); None without a plan phase."""
    from backend.models import LoadPlanWeek
    from backend.services import intensity_mix
    from backend.services.week_draft import build_stage

    try:
        rows = session.query(LoadPlanWeek).filter(LoadPlanWeek.user_id == user_id).order_by(LoadPlanWeek.week_start).all()
        weeks = [{"week_start": r.week_start, "phase": r.phase} for r in rows]
        cur = next((w for w in weeks if w["week_start"] == ws), None)
        if cur is None:
            return None
        target = intensity_mix.target_for(cur["phase"], build_stage(weeks, ws))
    except Exception:
        return None
    runs = []
    for r in draft_rows:
        st = r.structure if isinstance(getattr(r, "structure", None), dict) else {}
        if r.session_type == "run" and st.get("duration_minutes") and not st.get("race"):
            runs.append((float(st["duration_minutes"]), st.get("run_subtype"), st.get("intensity_mix")))
    for dd in days:
        for it in dd["items"]:
            if it.get("kind") == "run" and it.get("status") not in ("skipped", "missed") and it.get("duration_min"):
                runs.append((float(it["duration_min"]), it.get("run_subtype") or "easy", None))
    return intensity_mix.intensity_payload(runs, target)


def day_title(day: dict[str, Any], *, has_draft: bool, today: date) -> Optional[str]:
    """#2364: the one title for a day the phone and web show when it has no session of its own.

    Travel/blocked and recovery tags win, then a race, then the empty-day wording
    (same words as the Week board: past -> Nothing done, preferred rest -> Rest day, else Free day).
    A day with sessions or drafts has no title (the cards speak for themselves).
    """
    items = day.get("items") or []
    race = next((it for it in items if str(it.get("kind") or "").lower() == "race"), None)
    if race is not None:
        return race.get("name") or "Race"
    if day.get("blocked"):
        return day["blocked"].get("text") or day["blocked"].get("label")
    rec = day.get("recovery")
    if rec:
        base = f"Recovery after {rec['race_name']}" if rec.get("race_name") else "Recovery"
        return f"{base} \u00b7 day {rec.get('day')} of {rec.get('of')}"
    if items or has_draft or day.get("ghosts"):
        return None
    if str(day.get("date")) < today.isoformat():
        return "Nothing done"
    if day.get("is_preferred_rest"):
        return "Rest day"
    return "" if str(day.get("date")) == today.isoformat() else "Free day"


def week_payload(
    user_id: uuid.UUID,
    week_start: date,
    *,
    session: Session,
    today: Optional[date] = None,
    include_skipped: bool = False,
) -> dict[str, Any]:
    """#2112: the Week board / Log / Home / phone payload. Days -> cards from ``week_view``.

    Adds only what is not a card: preferred rest days, the draft strip and counts.
    """
    from backend.services.revamp_week_board import draft_allowed, draft_rows_for_week
    from backend.services.training_prefs import active_dict
    from backend.services.training_load import estimate_historical_pace_and_tss

    today = today or today_bangkok()
    ws = normalize_week_start(week_start)
    we = ws + timedelta(days=6)
    prefs = active_dict(session, user_id)
    rest_days = sorted({int(x) for x in (prefs.get("payload") or {}).get("rest_days") or [] if 0 <= int(x) <= 6})

    draft_rows = draft_rows_for_week(session, user_id, ws, we)
    drafts, dropped = [], False
    from backend.services import run_derive
    run_ctx = run_derive.load_ctx(session, user_id)
    for r in draft_rows:
        if not draft_allowed(r, today):
            session.delete(r)  # #2079: past, rest and race drafts are dropped when the week opens
            dropped = True
            continue
        drafts.append(_draft_item(session, r, today, run_ctx))
    if dropped:
        session.commit()

    view = week_view(session, user_id, ws, today=today)
    from backend.services.season import recovery_tags_for_week

    try:
        from backend.models import RevampLoadSettings
        from backend.services.v3_load_plan import merge_v3_settings, settings_from_row

        rec_settings = merge_v3_settings(settings_from_row(session.get(RevampLoadSettings, user_id)))
        rec_tags = recovery_tags_for_week(session, user_id, ws, rec_settings)
    except Exception:
        rec_tags = {}  # a missing tag never breaks the Week board
    try:
        from backend.services.v3_load_plan import _blocked_ranges

        blk_tags = {}
        for k in range(7):
            d = ws + timedelta(days=k)
            for lo, hi, lab, mode in _blocked_ranges(rec_settings):
                if lo <= d <= hi:
                    blk_tags[d.isoformat()] = {"label": lab, "mode": mode, "start": lo.isoformat(), "end": hi.isoformat(), "text": lab + (" \u00b7 easy only" if mode == "easy" else " \u00b7 no training")}
                    break
    except Exception:
        blk_tags = {}
    skipped_count = 0
    days = []
    for i, vd in enumerate(view["days"]):
        items = []
        for it in vd.get("items") or []:
            if it["status"] == "skipped":
                skipped_count += 1  # #2081: hidden unless the Show skipped toggle is on
                if not include_skipped:
                    continue
            items.append(it)
        d = ws + timedelta(days=i)
        days.append({
            "date": vd["date"], "weekday": i, "label": d.strftime("%a"), "state": vd["state"],
            "is_preferred_rest": i in rest_days, "rest_placeholder": i in rest_days and not items,
            "items": items, "ghosts": vd.get("ghosts") or [], "sections": vd.get("sections") or {},
            "recovery": rec_tags.get(vd["date"]),
            "blocked": blk_tags.get(vd["date"]),
        })
    from backend.models import RevampLoadSettings
    from backend.services.v3_load_plan import merge_v3_settings, settings_from_row
    from backend.services.week_draft import hard_days_check, long_run_share_check

    try:
        hard_hours = merge_v3_settings(settings_from_row(session.get(RevampLoadSettings, user_id))).get("hard_days_apart_hours")
    except Exception:
        hard_hours = 48
    hard_days = hard_days_check(
        [it for dd in days for it in dd["items"] if it.get("status") != "missed"] + drafts, hard_hours)
    live = [it for dd in days for it in dd["items"] if it["kind"] == "strength" and it["status"] in ("done", "planned")]
    km = week_km_totals([it for dd in days for it in dd["items"]], drafts)
    intensity = _week_intensity(session, user_id, ws, days, draft_rows)
    draft_by_day: dict[str, int] = {}
    for dr in drafts:
        draft_by_day[dr["planned_date"]] = draft_by_day.get(dr["planned_date"], 0) + int(round(float(dr.get("estimated_tss") or 0)))
    for dd in days:
        dd["draft_tss"] = draft_by_day.get(dd["date"], 0)
        dd["title"] = day_title(dd, has_draft=dd["date"] in draft_by_day, today=today)
    try:
        hours_available = merge_v3_settings(settings_from_row(session.get(RevampLoadSettings, user_id))).get("hours_available")
    except Exception:
        hours_available = None
    n_drafted = sum(1 for dr in drafts if str(dr.get("kind") or "").lower() == "strength")
    from backend.services.week_checks import check_line

    from backend.services.v3_load_plan import week_from_applied
    from backend.services.week_targets import week_bars, week_targets

    try:
        _settings = merge_v3_settings(settings_from_row(session.get(RevampLoadSettings, user_id)))
        _applied = week_from_applied(session, user_id, ws) or {}
    except Exception:
        _settings, _applied = merge_v3_settings(None), {}
    _strength_target = int(_settings.get("strength_count") or 2)
    targets = week_targets(
        items=[it for dd in days for it in dd["items"]], drafts=drafts,
        planned_km=_applied.get("planned_km"), planned_run_tss=_applied.get("training_tss"),
        strength_target=_strength_target, settings=_settings)
    checks = check_line(
        run_tss=targets["run_tss"]["check"],
        hard_days=hard_days, long_run_share=long_run_share_check(
            [it for dd in days for it in dd["items"] if it.get("status") != "missed"] + drafts),
        strength_kept=len(live), strength_drafted=n_drafted, strength_target=_strength_target, intensity=intensity,
        items=[it for dd in days for it in dd["items"]] + drafts, hours_available=hours_available, strength=targets["strength"])
    return {
        "km": km,
        "targets": targets,
        "bars": week_bars(targets),
        "checks": checks,
        "intensity": intensity,
        "week_start": ws.isoformat(), "week_end": we.isoformat(), "preferred_rest_days": rest_days,
        "days": days, "drafts": drafts, "skipped_count": skipped_count,
        "draft_tss": max(0, int(round(sum(float(i.get("estimated_tss") or 0) for i in drafts)))),
        "rules": {"strength_sessions": len(live)},
        "hard_days": hard_days,
        "long_run_share": long_run_share_check(
            [it for dd in days for it in dd["items"] if it.get("status") != "missed"] + drafts),
        "hard_days_apart_hours": hard_days["hours_apart"],
        "view": view,
        "estimate_baseline": estimate_historical_pace_and_tss(user_id, session) is not None,
    }
