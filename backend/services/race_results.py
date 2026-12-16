"""Race results owner (#2220): which past race a same-distance trend compares against.

Race effort = priority A or B, or a C race whose role is a racing role
(``race_roles.recalibrates``). C races run as a long run / fun run / train-through
are training, not race effort, and are skipped.
"""
from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import Race
from backend.services.race_roles import recalibrates
from backend.services.riegel import riegel_project


def is_race_effort(race) -> bool:
    if (race.priority or "A").upper() in ("A", "B"):
        return True
    return recalibrates(race)


def last_race_effort_results(session: Session, user_id: uuid.UUID, today: date) -> list:
    rows = (
        session.query(Race)
        .filter(Race.user_id == user_id, Race.status == "done", Race.actual_time_seconds.isnot(None),
                Race.distance_km.isnot(None), Race.race_date < today)
        .order_by(Race.race_date.desc())
        .all()
    )
    return [r for r in rows if is_race_effort(r)]


def trend_baseline(session: Session, user_id: uuid.UUID, today: date, canon_km: Optional[float],
                   target_km: Optional[float]) -> Optional[dict[str, Any]]:
    """Last same-distance race-effort result; else the last race-effort result at any
    distance converted to *target_km* via Riegel (``converted`` True); else None."""
    from backend.services.race_list import canonical_race_km

    efforts = last_race_effort_results(session, user_id, today)
    if canon_km:
        same = next((r for r in efforts if canonical_race_km(float(r.distance_km)) == canon_km), None)
        if same is not None:
            return {"race": same, "seconds": same.actual_time_seconds, "converted": False}
    if efforts and target_km:
        r = efforts[0]
        sec = riegel_project(r.actual_time_seconds, float(r.distance_km), float(target_km))
        if sec:
            return {"race": r, "seconds": sec, "converted": True}
    return None
