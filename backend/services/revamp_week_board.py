"""Seven-day plan board payload (P3-5)."""
from __future__ import annotations

from backend.services.request_memo import memoized
import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import PlannedSession, Workout
from backend.services.plan_match_payload import (
    planned_item_status,
    planned_tss_estimate,
    session_kind_for_workout,
)
from backend.services.training_month import _planned_kind
from backend.services.training_prefs import active_dict
from backend.services.training_load import estimate_historical_pace_and_tss
from backend.utils.time import today_bangkok
from backend.services.weekly_rollup import normalize_week_start


def _week_view(session, user_id, ws, today):
    from backend.services.week_view import week_view

    return week_view(session, user_id, ws, today=today)


def effective_plan_source(row: PlannedSession) -> str:
    ps = (getattr(row, "plan_source", None) or "user").strip().lower()
    if ps in ("coach", "support", "user", "draft", "mine"):
        return ps
    return "support"


def _planned_board_item(
    session: Session,
    row: PlannedSession,
    today: date,
    workout: Optional[Workout] = None,
) -> dict[str, Any]:
    st = planned_item_status(row, today)
    src = effective_plan_source(row)
    logged = float(workout.tss) if workout is not None and workout.tss is not None else None
    struct = row.structure if isinstance(row.structure, dict) else {}
    duration_min = struct.get("duration_minutes")
    logged_secs = getattr(workout, "duration_seconds", None) if workout is not None else None
    if logged_secs:
        duration_min = max(1, int(round(logged_secs / 60.0)))
    distance_km = struct.get("distance_km")
    run_subtype = struct.get("run_subtype")
    race = struct.get("race") if isinstance(struct.get("race"), dict) else None
    kind = _planned_kind(row.session_type)
    if race or run_subtype == "race":
        kind = "race"
    plan_name = row.name or row.session_type.replace("_", " ").title()
    # #2061: a done card shows the real session; the plan survives as small text.
    real_name = (getattr(workout, "name", None) or None) if workout is not None else None
    swapped = bool(getattr(row, "match_swapped", False)) and workout is not None
    return {
        "id": str(row.id),
        "planned_date": row.planned_date.isoformat(),
        "session_type": row.session_type,
        "kind": kind,
        "plan_name": plan_name if real_name else None,
        "replaced": swapped,
        "skip_reason": getattr(row, "skip_reason", None) if st == "skipped" else None,
        "run_subtype": run_subtype,
        "plan_source": src,
        "name": real_name or plan_name,
        "notes": row.notes,
        "status": st,
        "estimated_tss": logged if logged is not None else planned_tss_estimate(session, row),
        "logged_tss": logged,
        "duration_min": duration_min,
        "distance_km": float(distance_km) if distance_km is not None else None,
        "workout_id": str(workout.id) if workout is not None else None,
    }


def _logged_board_item(workout: Workout) -> dict[str, Any]:
    return {
        "id": str(workout.id),
        "workout_id": str(workout.id),
        "planned_date": workout.workout_date.isoformat(),
        "session_type": workout.workout_type,
        "kind": session_kind_for_workout(workout),
        "plan_source": "logged",
        "name": workout.name,
        "notes": workout.remarks,
        "status": "done",
        "estimated_tss": workout.tss,
        "logged_tss": workout.tss,
        "unplanned": True,
    }


def draft_allowed(row: PlannedSession, today: date) -> bool:
    """#2079: drafts never sit on past days and are never rest or race."""
    if row.planned_date < today:
        return False
    if (row.session_type or "") in ("rest", "race"):
        return False
    struct = row.structure if isinstance(row.structure, dict) else {}
    if struct.get("race") or struct.get("run_subtype") == "race":
        return False
    return True


@memoized("season_races")
def _season_race_items(session: Session, user_id: uuid.UUID, ws: date, we: date) -> dict[str, dict[str, Any]]:
    """#2079: races from Season always show as fixed race cards on their day."""
    from backend.models import Race
    from backend.services.race_tss_estimate import estimate_race_tss

    out: dict[str, dict[str, Any]] = {}
    races = (
        session.query(Race)
        .filter(Race.user_id == user_id, Race.race_date >= ws, Race.race_date <= we)
        .order_by(Race.race_date)
        .all()
    )
    for r in races:
        try:
            tss = (estimate_race_tss(r, getattr(r, "status_estimate_sec", None), session=session) or {}).get("tss")
        except Exception:
            tss = None
        tss = max(0, int(round(float(tss)))) if tss else None
        out[r.race_date.isoformat()] = {
            "id": f"race-{r.id}",
            "planned_date": r.race_date.isoformat(),
            "session_type": "run",
            "kind": "race",
            "run_subtype": "race",
            "plan_source": "race",
            "name": r.name,
            "status": "planned",
            "priority": str(getattr(r, "priority", None) or "C").upper(),
            "estimated_tss": tss,
            "logged_tss": None,
            "distance_km": float(r.distance_km) if r.distance_km is not None else None,
            "fixed": True,
        }
    return out


@memoized("week_board")
def week_board(
    user_id: uuid.UUID,
    week_start: date,
    *,
    session: Session,
    today: Optional[date] = None,
    include_skipped: bool = False,
) -> dict[str, Any]:
    today = today or today_bangkok()
    ws = normalize_week_start(week_start)
    we = ws + timedelta(days=6)
    prefs = active_dict(session, user_id)
    rest_days = sorted({int(d) for d in (prefs.get("payload") or {}).get("rest_days") or [] if 0 <= int(d) <= 6})

    rows = (
        session.query(PlannedSession)
        .filter(
            PlannedSession.user_id == user_id,
            PlannedSession.planned_date >= ws,
            PlannedSession.planned_date <= we,
        )
        .order_by(PlannedSession.planned_date, PlannedSession.created_at)
        .all()
    )
    workouts = (
        session.query(Workout)
        .filter(
            Workout.user_id == user_id,
            Workout.workout_date >= ws,
            Workout.workout_date <= we,
        )
        .order_by(Workout.workout_date, Workout.start_time)
        .all()
    )
    by_wid = {w.id: w for w in workouts}
    matched_ids = {r.matched_workout_id for r in rows if r.matched_workout_id}
    by_date: dict[str, list[dict[str, Any]]] = {}
    draft_items: list[dict[str, Any]] = []
    dropped = False
    skipped_count = 0
    for r in rows:
        if (r.status or "") == "skipped":
            # #2081: hidden by default; the Show skipped toggle brings them back.
            skipped_count += 1
            if not include_skipped:
                continue
        if (r.status or "") == "draft":
            if not draft_allowed(r, today):
                # #2079: past, rest and race drafts are dropped when the week opens.
                session.delete(r)
                dropped = True
                continue
            it = _planned_board_item(session, r, today, None)
            it["status"] = "draft"
            draft_items.append(it)
            continue
        by_date.setdefault(r.planned_date.isoformat(), []).append(
            _planned_board_item(session, r, today, by_wid.get(r.matched_workout_id))
        )
    for w in workouts:
        if w.id in matched_ids:
            continue
        by_date.setdefault(w.workout_date.isoformat(), []).append(_logged_board_item(w))

    if dropped:
        session.commit()
    for iso, race_item in _season_race_items(session, user_id, ws, we).items():
        existing = by_date.setdefault(iso, [])
        if not any(x.get("kind") == "race" for x in existing):
            existing.append(race_item)

    days: list[dict[str, Any]] = []
    for i in range(7):
        d = ws + timedelta(days=i)
        iso = d.isoformat()
        is_rest = i in rest_days and not by_date.get(iso)
        days.append(
            {
                "date": iso,
                "weekday": i,
                "label": d.strftime("%a"),
                "is_preferred_rest": i in rest_days,
                "rest_placeholder": is_rest,
                "items": by_date.get(iso, []),
            }
        )

    live = [
        it
        for d in days
        for it in d["items"]
        if it.get("kind") == "strength" and it.get("status") in ("done", "planned")
    ]
    estimate_baseline = estimate_historical_pace_and_tss(user_id, session)
    return {
        "week_start": ws.isoformat(),
        "week_end": we.isoformat(),
        "preferred_rest_days": rest_days,
        "days": days,
        "drafts": draft_items,
        "skipped_count": skipped_count,
        "draft_tss": max(0, int(round(sum(float(i.get("estimated_tss") or 0) for i in draft_items)))),
        # #2061: rules count only done + still-planned sessions.
        "rules": {"strength_sessions": len(live)},
        # #2051: canonical days/states/totals/next shared by every screen.
        "view": _week_view(session, user_id, ws, today),
        "estimate_baseline": estimate_baseline is not None,
    }