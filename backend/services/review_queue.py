"""Review queue (#2053) shared by /api/workouts/review-queue and the phone bundle (#2065)."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from backend.models import Workout
from backend.services.plan_match_payload import plan_match_map


def review_queue_dict(w: Any, plan_match: Any) -> dict:
    # #2138: the type pill shows what the week board shows (reviewed, else inferred).
    from backend.services.week_view import _workout_kind, infer_run_subtype, type_label

    kind = _workout_kind(w)
    sub = infer_run_subtype(w) if kind in ("run", "race") else None
    return {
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
        "plan_match": plan_match,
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
    return [review_queue_dict(w, matches.get(str(w.id))) for w in rows]
