"""Shared workout review rules — one owner for the web routes and phone sync (#2236)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from backend.models import Workout

RUN_SUBTYPE_VALUES = frozenset({"interval", "longrun", "easy", "tempo", "race"})
RUN_SUBTYPE_ALIASES = {
    "intervals": "interval",
    "long": "longrun",
    "long_run": "longrun",
    "long-run": "longrun",
}


def canonical_run_subtype(value: Optional[str]) -> Optional[str]:
    """Map a UI label onto the stored run_subtype, or None if invalid."""
    if value is None:
        return None
    key = str(value).strip().lower()
    if not key:
        return None
    key = RUN_SUBTYPE_ALIASES.get(key, key)
    return key if key in RUN_SUBTYPE_VALUES else None


def valid_effort(value) -> int:
    """Session effort must be an int 1-10 (same rule as PATCH /api/workouts)."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValueError("session_effort must be 1–10")
    if not (1 <= n <= 10):
        raise ValueError("session_effort must be 1–10")
    return n


def mark_reviewed(session: Session, workout: Workout) -> Workout:
    """Mark reviewed; confirming a race-plan RPE suggestion makes it the user's RPE (#2185)."""
    if workout.reviewed_at is None:
        workout.reviewed_at = datetime.now(timezone.utc)
        if workout.session_effort is None:
            from backend.models import Race

            race = session.query(Race).filter(Race.workout_id == workout.id).first()
            if race is not None and race.planned_rpe is not None:
                workout.session_effort = race.planned_rpe
        session.flush()
    return workout
