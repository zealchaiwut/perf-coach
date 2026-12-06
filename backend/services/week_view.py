"""One week, everywhere (#2051).

``week_view(session, user_id, week_start)`` is the single source for the days
and totals shown on Home, Training > Week, the Log calendar and /m/*.
Week = Monday..Sunday in Asia/Bangkok. Draft sessions are never included
(they live in the Training > Week draft strip until accepted).

Day states: done | missed | skipped | rest | today | upcoming.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any, Callable, Optional

from backend.services.plan_match_payload import planned_item_status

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
    from backend.services.weekly_rollup import session_local_date

    return session_local_date(w)


def build_week_view(
    planned_rows: list,
    workouts: list,
    week_start: date,
    today: date,
    *,
    target_tss: Optional[float] = None,
    estimate_tss: Optional[Callable[[Any], Optional[float]]] = None,
) -> dict[str, Any]:
    """Pure core: no DB access. ``planned_rows`` may include drafts (dropped)."""
    ws, we = week_bounds(week_start)
    estimate_tss = estimate_tss or (lambda r: None)
    rows = [r for r in planned_rows if is_accepted(r) and ws <= r.planned_date <= we]
    wk = [w for w in workouts if ws <= _local_date(w) <= we]
    by_wid = {w.id: w for w in wk}
    matched = {r.matched_workout_id for r in rows if r.matched_workout_id}

    days: list[dict[str, Any]] = []
    done_tss = planned_tss = 0
    done_km = 0.0
    for i in range(7):
        d = ws + timedelta(days=i)
        planned_items = []
        for r in sorted((r for r in rows if r.planned_date == d), key=lambda r: str(r.created_at or "")):
            st = planned_item_status(r, today)
            w = by_wid.get(r.matched_workout_id) if r.matched_workout_id else None
            est = estimate_tss(r)
            planned_items.append(
                {
                    "id": str(r.id),
                    "date": d.isoformat(),
                    "name": r.name,
                    "session_type": r.session_type,
                    "source": getattr(r, "plan_source", None) or "mine",
                    "status": st,
                    "swapped": bool(getattr(r, "match_swapped", False)),
                    "estimated_tss": _tss_int(est) if est is not None else None,
                    "match": (
                        {"workout_id": str(w.id), "name": w.name, "tss": _tss_int(w.tss)}
                        if w is not None
                        else ({"workout_id": str(r.matched_workout_id)} if r.matched_workout_id else None)
                    ),
                }
            )
            if st == "planned":
                planned_tss += _tss_int(est)
        done_items = []
        for w in sorted((w for w in wk if _local_date(w) == d), key=lambda w: str(w.start_time or "")):
            done_tss += _tss_int(w.tss)
            done_km += float(w.distance_km or 0)
            pid = next((p["id"] for p in planned_items if p["match"] and p["match"]["workout_id"] == str(w.id)), None)
            done_items.append(
                {
                    "workout_id": str(w.id),
                    "name": w.name,
                    "workout_type": w.workout_type,
                    "tss": _tss_int(w.tss),
                    "distance_km": float(w.distance_km) if w.distance_km is not None else None,
                    "match": {"planned_id": pid} if pid else None,
                }
            )
        outstanding = [p for p in planned_items if p["status"] == "planned"]
        if d > today:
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
        days.append({"date": d.isoformat(), "state": state, "planned": planned_items, "done": done_items})

    return {
        "week_start": ws.isoformat(),
        "week_end": we.isoformat(),
        "days": days,
        "totals": {
            "done_tss": done_tss,
            "planned_tss": planned_tss,
            "target_tss": _tss_int(target_tss) if target_tss is not None else None,
            "km": round(done_km, 1),
        },
        "today": today_item(days, today),
        "next": next_session(days, today),
    }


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


def week_view(session, user_id, week_start: date, *, today: Optional[date] = None) -> dict[str, Any]:
    from backend.models import PlannedSession, Workout
    from backend.services.plan_match_payload import planned_tss_estimate
    from backend.utils.time import today_bangkok

    today = today or today_bangkok()
    uid = user_id if isinstance(user_id, uuid.UUID) else uuid.UUID(str(user_id))
    ws, we = week_bounds(week_start)
    planned = (
        session.query(PlannedSession)
        .filter(PlannedSession.user_id == uid, PlannedSession.planned_date >= ws, PlannedSession.planned_date <= we)
        .all()
    )
    workouts = (
        session.query(Workout)
        .filter(Workout.user_id == uid, Workout.workout_date >= ws - timedelta(days=1), Workout.workout_date <= we + timedelta(days=1))
        .all()
    )
    target = None
    try:
        from backend.services.revamp_load_plan import chronic_weekly_tss, week_target_and_phase

        meta = week_target_and_phase(
            uid, ws, session=session, chronic_baseline=chronic_weekly_tss(session, uid, today), today=today
        )
        target = (meta or {}).get("target_tss")
    except Exception:
        target = None
    return build_week_view(
        planned, workouts, ws, today, target_tss=target, estimate_tss=lambda r: planned_tss_estimate(session, r)
    )
