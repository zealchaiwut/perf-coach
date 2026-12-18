"""V3-2 season cut: one season per A race, named after it."""
from __future__ import annotations

import calendar
import uuid
from datetime import date, datetime, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import Race, Workout
from backend.services.race_tss_estimate import v3_race_payload_fields
from backend.utils.time import today_bangkok

DEFAULT_A_RECOVERY_DAYS = 14
DEFAULT_SEASON_MONTHS = 6


def months_before(d: date, months: int = DEFAULT_SEASON_MONTHS) -> date:
    """Calendar months before a date, clamped to the last day of the target month."""
    month = d.month - months
    year = d.year
    while month <= 0:
        month += 12
        year -= 1
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(d.day, last))


def manual_season_start(race, race_date: date) -> Optional[date]:
    """A date the athlete set on this A race, only when it is before race day."""
    raw = getattr(race, "season_start", None)
    if isinstance(raw, datetime):
        raw = raw.date()
    if not isinstance(raw, date):
        return None
    if raw >= race_date:
        return None
    return raw


def recovery_days_from_settings(settings: Optional[dict[str, Any]]) -> int:
    if not settings:
        return DEFAULT_A_RECOVERY_DAYS
    raw = settings.get("recovery_after_a_days")
    if raw is None:
        raw = settings.get("recovery_after_days")
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return DEFAULT_A_RECOVERY_DAYS
    return max(0, min(val, 60))


def _season_name(race) -> str:
    name = (getattr(race, "name", None) or "Race").strip()
    if name.lower().endswith("season"):
        return name
    return f"{name} season"


def cut_seasons(
    a_races: list,
    *,
    recovery_days: int = DEFAULT_A_RECOVERY_DAYS,
    first_activity: Optional[date] = None,
    today: Optional[date] = None,
) -> list[dict[str, Any]]:
    """Split the calendar at A races.

    A season ends on its A-race date. Recovery is the next ``recovery_days``
    calendar days. The following season starts the day after recovery ends.
    The first A race starts six months before race day. A ``season_start``
    set on the race replaces either of those. Zero A races → one open season
    that still begins at ``first_activity``.
    """
    today = today or date.today()
    ordered = sorted(a_races, key=lambda r: r.race_date)
    if not ordered:
        start = first_activity
        return [
            {
                "name": "Open season",
                "start": start,
                "end": None,
                "a_race": None,
                "recovery_start": None,
                "recovery_end": None,
                "open": True,
            }
        ]

    out: list[dict[str, Any]] = []
    for i, race in enumerate(ordered):
        manual = manual_season_start(race, race.race_date)
        if manual is not None:
            start = manual
        elif i == 0:
            start = months_before(race.race_date, DEFAULT_SEASON_MONTHS)
        else:
            prev = ordered[i - 1]
            rec_end = prev.race_date + timedelta(days=recovery_days)
            start = rec_end + timedelta(days=1)
        if start > race.race_date:
            start = race.race_date
        rec_start = race.race_date + timedelta(days=1)
        rec_end = race.race_date + timedelta(days=recovery_days)
        out.append(
            {
                "name": _season_name(race),
                "start": start,
                "end": race.race_date,
                "a_race": race,
                "recovery_start": rec_start,
                "recovery_end": rec_end,
                "open": False,
            }
        )
    return out


def _first_activity_date(session: Session, user_id) -> Optional[date]:
    row = (
        session.query(Workout.workout_date)
        .filter(Workout.user_id == user_id, Workout.workout_date.isnot(None))
        .order_by(Workout.workout_date.asc())
        .first()
    )
    return row[0] if row else None


def seasons_for_user(
    session: Session,
    user_id: uuid.UUID,
    *,
    today: Optional[date] = None,
    recovery_days: Optional[int] = None,
    settings: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    today = today or today_bangkok()
    days = recovery_days if recovery_days is not None else recovery_days_from_settings(settings)
    a_races = (
        session.query(Race)
        .filter(
            Race.user_id == user_id,
            Race.priority == "A",
            Race.status != "abandoned",
            Race.race_type == "race",
        )
        .order_by(Race.race_date.asc())
        .all()
    )
    first = _first_activity_date(session, user_id)
    return cut_seasons(a_races, recovery_days=days, first_activity=first, today=today)


def current_season_index(seasons: list[dict[str, Any]], today: date) -> int:
    if not seasons:
        return 0
    for i, s in enumerate(seasons):
        start = s.get("start")
        end = s.get("end")
        rec_end = s.get("recovery_end")
        # During recovery after this A race we still sit "after" the season.
        if start and today < start:
            return max(0, i - 1)
        if end is None:
            return i
        if start and start <= today <= end:
            return i
        if rec_end and end < today <= rec_end:
            return i
    return len(seasons) - 1


def races_in_span(races: list, start: Optional[date], end: Optional[date]) -> list:
    out = []
    for r in races:
        d = r.race_date
        if start and d < start:
            continue
        if end and d > end:
            continue
        out.append(r)
    return out


def season_payload(
    session: Session,
    user_id: uuid.UUID,
    *,
    today: Optional[date] = None,
    settings: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """GET /api/season body: current + neighbours, races, recovery, today."""
    today = today or today_bangkok()
    seasons = seasons_for_user(session, user_id, today=today, settings=settings)
    all_races = (
        session.query(Race)
        .filter(Race.user_id == user_id, Race.status != "abandoned")
        .order_by(Race.race_date.asc())
        .all()
    )
    idx = current_season_index(seasons, today)
    neighbours = []
    for i, s in enumerate(seasons):
        a = s.get("a_race")
        start, end = s.get("start"), s.get("end")
        span_races = races_in_span(all_races, start, end)
        rec = None
        if s.get("recovery_start") and s.get("recovery_end"):
            rec = {
                "start": s["recovery_start"].isoformat(),
                "end": s["recovery_end"].isoformat(),
            }
        neighbours.append(
            {
                "index": i,
                "name": s["name"],
                "start": start.isoformat() if start else None,
                "end": end.isoformat() if end else None,
                "a_race_id": str(a.id) if a is not None else None,
                "a_race_name": a.name if a is not None else None,
                "recovery": rec,
                "is_current": i == idx,
                "races": [_race_row(session, r) for r in span_races],
            }
        )
    current = neighbours[idx] if neighbours else None
    return {
        "today": today.isoformat(),
        "current": current,
        "seasons": neighbours,
        "position": {
            "season_index": idx,
            "season_name": current["name"] if current else None,
        },
    }


def _race_row(session: Session, race: Race) -> dict[str, Any]:
    from backend.services.race_list import _base
    from backend.services.race_finish_estimate import estimate_race_finish

    row = _base(race)
    est_sec = None
    if str(race.priority or "A").upper() != "C":
        try:
            est = estimate_race_finish(race.user_id, race, db=session)
            if est and not est.get("unavailable"):
                est_sec = est.get("est_sec")
        except Exception:
            est_sec = None
    row.update(v3_race_payload_fields(race, status_estimate_sec=est_sec, session=session))
    row["role_label"] = row.get("role_label")
    return row
