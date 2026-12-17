"""Duplicate / freeze guard for race writes (#2233).

A race create is rejected (409) when the user already has a race with the same
name (case- and whitespace-insensitive) on the same date, or when the user's
previous race was created less than ``RACE_CREATE_FREEZE_SECONDS`` ago.
Edits skip the freeze but still reject a name+date clash with *another* race.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select

RACE_CREATE_FREEZE_SECONDS = 30
FREEZE_MESSAGE = "A race was just added. Wait a few seconds."
DUPLICATE_MESSAGE = "A race with this name already exists on that date."


def now() -> datetime:
    """Clock seam; tests patch this."""
    return datetime.now(timezone.utc)


def norm_name(name: str | None) -> str:
    return " ".join((name or "").split()).lower()


def find_clash(session, user_id, name, race_date, exclude_id=None):
    from backend.models import Race

    q = select(Race.id, Race.name).where(Race.user_id == user_id, Race.race_date == race_date)
    if exclude_id is not None:
        q = q.where(Race.id != exclude_id)
    target = norm_name(name)
    return any(norm_name(n) == target for _id, n in session.execute(q).all())


def last_create_at(session, user_id):
    from backend.models import Race

    return session.execute(select(func.max(Race.created_at)).where(Race.user_id == user_id)).scalar()


def check_create(session, user_id, name, race_date) -> None:
    if find_clash(session, user_id, name, race_date):
        raise HTTPException(status_code=409, detail=DUPLICATE_MESSAGE)
    last = last_create_at(session, user_id)
    if last is not None:
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        if (now() - last).total_seconds() < RACE_CREATE_FREEZE_SECONDS:
            raise HTTPException(status_code=409, detail=FREEZE_MESSAGE)


def check_edit(session, user_id, race_id, name, race_date) -> None:
    if find_clash(session, user_id, name, race_date, exclude_id=race_id):
        raise HTTPException(status_code=409, detail=DUPLICATE_MESSAGE)
