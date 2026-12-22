"""V-3 weekly targets card: one payload owner, ``weekly_targets_status(session, user_id, week_start)``.

Targets come from ``base_targets`` (V-1); done counts come from ``workouts`` (the rows the Log lists), in
one query: runs, Z2 minutes (``Workout.zone2_minutes``), strides (runs with ``drills_minutes`` > 0), strength
sessions, km, and the run intensity mix (``intensity_mix.intensity_payload``, the Week board's owner).
Returns None outside a base week, so the card is hidden there. No maths in JS.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import Workout
from backend.services import base_targets as bt
from backend.services import intensity_mix


def done_counts(rows: list[tuple]) -> dict[str, Any]:
    """Pure: rows are (workout_type, zone2_minutes, distance_km, drills_minutes, duration_seconds, run_subtype)."""
    done = {"run_count": 0, "z2_minutes": 0, "strides_sessions": 0, "strength_sessions": 0, "km": 0.0}
    runs: list[tuple[float, Optional[str], Optional[list]]] = []
    for wt, z2, km, drills, dur, sub in rows:
        if wt == "run":
            done["run_count"] += 1
            done["z2_minutes"] += int(z2 or 0)
            done["km"] += float(km or 0)
            if (drills or 0) > 0:
                done["strides_sessions"] += 1
            if dur:
                runs.append((float(dur) / 60.0, sub or "easy", None))
        elif wt == "strength":
            done["strength_sessions"] += 1
    done["km"] = round(done["km"], 1)
    return {"done": done, "runs": runs}


def _item(key: str, label: str, done: Any, target: Any, suggested: Any) -> dict[str, Any]:
    pct = None
    if target:
        pct = min(100, int(round(100.0 * float(done) / float(target))))
    return {"key": key, "label": label, "done": done, "target": target, "suggested": suggested, "pct": pct,
            "met": bool(target) and float(done) >= float(target)}


def weekly_targets_status(session: Session, user_id: uuid.UUID, week_start: date) -> Optional[dict[str, Any]]:
    ws = week_start - timedelta(days=week_start.weekday())
    t = bt.base_targets(session, user_id, ws)
    if t is None:
        return None
    rows = (
        session.query(Workout.workout_type, Workout.zone2_minutes, Workout.distance_km, Workout.drills_minutes,
                      Workout.duration_seconds, Workout.run_subtype)
        .filter(Workout.user_id == user_id, Workout.workout_date >= ws, Workout.workout_date <= ws + timedelta(days=6))
        .all()
    )
    agg = done_counts(rows)
    d, sug = agg["done"], t.get("suggested") or {}
    items = [
        _item("run_count", "Runs", d["run_count"], t.get("run_count"), sug.get("run_count")),
        _item("z2_minutes", "Z2 minutes", d["z2_minutes"], t.get("z2_minutes"), sug.get("z2_minutes")),
        _item("strides_sessions", "Strides", d["strides_sessions"], t.get("strides_sessions"), sug.get("strides_sessions")),
        _item("strength_sessions", "Strength", d["strength_sessions"], t.get("strength_sessions"), sug.get("strength_sessions")),
    ]
    if t.get("km"):
        items.append(_item("km", "km", d["km"], t.get("km"), sug.get("km")))
    target_mix = dict(zip(("z1", "z2", "z3"), bt.INTENSITY_TARGET))
    return {
        "week_start": ws.isoformat(),
        "label": t.get("label"),
        "week_no": t.get("week_no"),
        "weeks_total": t.get("weeks_total"),
        "kind": t.get("kind"),
        "block_id": t.get("block_id"),
        "edited": bool(t.get("edited")),
        "items": items,
        "intensity": intensity_mix.intensity_payload(agg["runs"], target_mix),
    }
