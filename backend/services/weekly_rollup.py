"""Date helpers + race briefs for the Log header.

The week builders (weekly_rollup / weekly_rollups) were removed in #2051:
every week total now comes from ``backend.services.week_view``.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import Race, Workout
from backend.utils.time import to_bangkok


def bangkok_week_start(d: date) -> date:
    """Monday containing calendar date ``d`` (Bangkok week semantics)."""
    return d - timedelta(days=d.weekday())


def normalize_week_start(week_start: date) -> date:
    """Accept any date in the week; return that week's Monday."""
    return bangkok_week_start(week_start)


def session_local_date(workout: Workout) -> date:
    """Local (Bangkok) calendar date for week membership."""
    st = getattr(workout, "start_time", None)
    if st is not None:
        try:
            d = to_bangkok(st).date()
            if isinstance(d, date):
                return d
        except (ValueError, TypeError, AttributeError):
            pass
    return workout.workout_date


def next_race_brief(session: Session, user_id, today: date) -> Optional[dict[str, Any]]:
    """Compact next planned race for Log subtitle; None when none upcoming."""
    row = (
        session.query(Race)
        .filter(
            Race.user_id == user_id,
            Race.status == "planned",
            Race.race_date >= today,
        )
        .order_by(Race.race_date.asc())
        .first()
    )
    if row is None:
        return None
    race_date = row.race_date.isoformat() if getattr(row, "race_date", None) else None
    days = (row.race_date - today).days if getattr(row, "race_date", None) else None
    return {
        "name": row.name,
        "race_date": race_date,
        "priority": row.priority,
        "days": days,
    }


def upcoming_races_brief(session: Session, user_id, today: date, limit: int = 3) -> list[dict[str, Any]]:
    rows = (
        session.query(Race)
        .filter(
            Race.user_id == user_id,
            Race.status == "planned",
            Race.race_date >= today,
        )
        .order_by(Race.race_date.asc())
        .limit(limit)
        .all()
    )
    out: list[dict[str, Any]] = []
    for row in rows:
        race_date = row.race_date.isoformat() if getattr(row, "race_date", None) else None
        days = (row.race_date - today).days if getattr(row, "race_date", None) else None
        out.append(
            {
                "name": row.name,
                "race_date": race_date,
                "priority": row.priority,
                "days": days,
            }
        )
    return out


def rollup_for_export(week: dict[str, Any]) -> dict[str, Any]:
    """Shape for coach export ``training.weekly_rollups``."""
    return {
        "week_start": week["week_start"],
        "sessions": week["session_count"],
        "tss": week["tss_total"],
        "distance_km": week["distance_km"],
        "hours": week["hours"],
        "runs": week.get("runs", 0),
        "strength": week.get("strength", 0),
        "partial": week["partial"],
    }
