"""Review queue (#2053) shared by /api/workouts/review-queue and the phone bundle (#2065)."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from backend.models import Workout
from backend.services.plan_match_payload import plan_match_map


def _source_label(w: Any) -> Any:
    src = (getattr(w, "source", None) or "").lower()
    return src.capitalize() if src in __import__("backend.services.source_registry", fromlist=["x"]).synced_keys() else None


def review_queue_dict(w: Any, plan_match: Any, race: Any = None, plan_link: Any = None) -> dict:
    # #2138: the type pill shows what the week board shows (reviewed, else inferred).
    from backend.services.week_view import _workout_kind, infer_run_subtype, type_label

    kind = _workout_kind(w)
    if race is not None:
        kind = "race"  # #2185: type fixed by the race link
    sub = infer_run_subtype(w) if kind in ("run", "race") else None
    from backend.services.race_roles import review_state

    from backend.services.revamp_home import workout_display_name

    state = review_state(w, race)
    dn = workout_display_name(w, race)
    return {
        "name_display": dn["name"],
        "subtitle": dn["subtitle"],
        "inferred_run_subtype": None if w.run_subtype else sub,
        "race_id": str(race.id) if race is not None else None,
        "rpe_suggested": state["rpe_suggested"],
        "suggested_rpe": state["rpe"] if state["rpe_suggested"] else None,
        "kind": kind,
        "type_label": type_label(kind, "race" if kind == "race" else sub),
        "id": str(w.id),
        "date": w.workout_date.isoformat(),
        "name": w.name,
        "type": w.workout_type,
        "run_subtype": w.run_subtype,
        "km": float(w.distance_km) if w.distance_km is not None else None,
        "duration_seconds": w.duration_seconds,
        "tss": max(0, round(float(w.tss))) if w.tss is not None else None,
        "session_effort": w.session_effort,
        "remarks": w.remarks,
        "source": _source_label(w),
        "plan_match": plan_match,
        "plan_link": plan_link,
        "execution": getattr(w, "execution", None),  # #2273
    }


def review_queue(session: Session, user_id, today: date, match_fn=plan_match_map) -> list[dict]:
    """Unreviewed workouts dated in the last 7 days, oldest first."""
    rows = (
        session.query(Workout)
        .filter(
            Workout.user_id == user_id,
            Workout.reviewed_at.is_(None),
            Workout.workout_date >= today - timedelta(days=6),
            Workout.workout_date <= today,
        )
        .order_by(Workout.workout_date.asc(), Workout.start_time.asc().nullsfirst(), Workout.created_at.asc())
        .all()
    )
    matches = match_fn(session, [w.id for w in rows])
    from backend.models import Race
    from backend.services.race_roles import auto_link_races, review_state

    if rows and auto_link_races(session, user_id, dates={w.workout_date for w in rows}):
        session.flush()
    race_by_wid = {}
    if rows:
        race_by_wid = {
            r.workout_id: r
            for r in session.query(Race).filter(Race.user_id == user_id, Race.workout_id.in_([w.id for w in rows])).all()
        }
    _fill_execution(session, user_id, rows)
    out = []
    for w in rows:
        race = race_by_wid.get(w.id)
        if review_state(w, race)["reviewed"]:
            continue  # type + RPE set by the user (or race-fixed type + RPE)
        out.append(review_queue_dict(w, matches.get(str(w.id)), race))
    if out:
        from backend.services.plan_link import plan_links_for

        shown = {item["id"] for item in out}
        links = plan_links_for(session, user_id, [w for w in rows if str(w.id) in shown], today)
        by_id = {str(k): v for k, v in links.items()}
        for item in out:
            item["plan_link"] = by_id.get(item["id"])
    return out


def _fill_execution(session: Session, user_id, rows: list) -> None:
    """#2273: compute and store execution for rows linked to a planned quality session (one query)."""
    todo = [w for w in rows if getattr(w, "execution", None) is None]
    if not todo:
        return
    from backend.models import PlannedSession
    from backend.services.execution import ensure_execution

    planned = {p.matched_workout_id: p for p in session.query(PlannedSession).filter(
        PlannedSession.user_id == user_id, PlannedSession.status != "draft",
        PlannedSession.matched_workout_id.in_([w.id for w in todo])).all()}
    for w in todo:
        p = planned.get(w.id)
        if p is not None:
            ensure_execution(session, w, p)
