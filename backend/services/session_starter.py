"""#2413 Starter content for a session whose type was just picked (new session, or a change to another kind).

Pure builders (no DB) plus ``starter_inputs`` (two reads). Sizes come from the week-draft owners in
``session_builder``: Long from the recent longest run, Easy / Recovery from the usual easy run; with no history one
main section of 30 minutes (60 for Long). Ladder types take the user's current ladder step in
``session_type._ladder_content``; strength, plyo and mobility start with one empty section."""
from __future__ import annotations

import statistics
from datetime import timedelta
from typing import Any, Optional

from backend.services import session_builder

DEFAULT_MINUTES = 30
DEFAULT_LONG_MINUTES = 60
EMPTY_SECTION_NAME = {"strength": "Main", "plyo": "Plyo", "mobility": "Mobility"}


def starter_inputs(db, user_id, today) -> dict[str, Optional[float]]:
    """{recent_longest, usual_easy} in minutes from the user's own runs (None without history)."""
    from backend.models import Workout
    from backend.services.athlete_profile import athlete_profile

    recent = None
    try:
        recent = (((athlete_profile(db, user_id, today).get("history") or {}).get("longest_run_4w") or {})
                  .get("minutes"))
    except Exception:
        recent = None
    mins: list[float] = []
    try:
        rows = (db.query(Workout.duration_seconds)
                .filter(Workout.user_id == user_id, Workout.run_subtype == "easy",
                        Workout.workout_date >= today - timedelta(days=28), Workout.workout_date <= today,
                        Workout.duration_seconds.isnot(None)).all())
        mins = [r[0] / 60.0 for r in rows if r[0] and r[0] > 0]
    except Exception:
        mins = []
    return {"recent_longest": float(recent) if recent else None,
            "usual_easy": round(statistics.median(mins)) if mins else None}


def starter_sections(tkind: str, type_key: str, ctx: Optional[dict], inputs: Optional[dict]) -> list[dict]:
    """The sections a freshly picked type opens with."""
    if tkind != "run":
        return [{"type": "straight", "name": EMPTY_SECTION_NAME.get(tkind, "Main"), "exercises": []}]
    ctx = ctx or {}
    inputs = inputs or {}
    th, zones = ctx.get("thresholds") or {}, ctx.get("zones")
    if type_key == "long":
        recent = inputs.get("recent_longest")
        mins = session_builder.long_minutes(recent)[0] if recent else DEFAULT_LONG_MINUTES
        return session_builder.build_long("long_easy", mins, th, zones)["sections"]
    easy = inputs.get("usual_easy") or DEFAULT_MINUTES
    mins = easy if type_key in ("easy", "recovery", "easy_strides") else DEFAULT_MINUTES
    return session_builder.build_easy(mins, th, zones, strides=type_key == "easy_strides")["sections"]
