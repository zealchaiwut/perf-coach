"""Convert legacy session rows to schema_version 2 and report the outcome."""
from __future__ import annotations

import json
from datetime import date, timedelta

from backend.utils.time import today_bangkok
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import PlannedSession, Workout, WorkoutExercise, WorkoutTemplate
from backend.services.session_schema import SCHEMA_VERSION, convert_legacy, validate_session

WINDOW_WEEKS = 12
_STRENGTHISH = ("strength", "plyo", "mobility")


def _kind(raw: Optional[str], default: str = "strength") -> str:
    k = (raw or "").lower()
    if k in ("run", "strength", "plyo", "mobility"):
        return k
    if "run" in k:
        return "run"
    return default


def _convert_checked(legacy: Any, **kw) -> dict:
    s = convert_legacy(legacy, **kw)
    errs = validate_session(s)
    if errs:
        raise ValueError(f"{errs[0]['path']}: {errs[0]['message']}")
    return s


def workout_legacy_exercises(rows: list[WorkoutExercise]) -> list[dict]:
    out = []
    for r in sorted(rows, key=lambda r: r.display_order or 0):
        ex: dict[str, Any] = {"name": r.name}
        if r.block:
            ex["block"] = r.block
        sets = None
        if r.sets_json:
            try:
                sets = json.loads(r.sets_json)
            except ValueError:
                raise ValueError(f"exercise '{r.name}': sets_json is not valid JSON")
        if isinstance(sets, list):
            ex["sets"] = sets
        elif r.sets and r.reps:
            ex["sets"] = r.sets
            ex["reps"] = r.reps
            if r.weight_kg is not None:
                ex["kg"] = float(r.weight_kg)
        out.append(ex)
    return out


def migrate(session: Session, *, today: Optional[date] = None, dry_run: bool = False) -> dict[str, Any]:
    """Backfill session_v2 on planned_sessions, workouts and workout_templates.

    Planned sessions and logged workouts: last WINDOW_WEEKS weeks. Templates: all.
    Returns {"converted": {...}, "skipped": [{table,id,reason}], ...}.
    """
    since = (today or today_bangkok()) - timedelta(weeks=WINDOW_WEEKS)
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "converted": {"planned_sessions": 0, "workouts": 0, "workout_templates": 0},
        "skipped": [],
    }

    def skip(table: str, row_id: Any, reason: str) -> None:
        report["skipped"].append({"table": table, "id": str(row_id), "reason": reason})

    # Drafts are unaccepted proposals, not plan; exclude them (see test_plan_source_drafts guard).
    for ps in session.query(PlannedSession).filter(
        PlannedSession.status != "draft", PlannedSession.planned_date >= since
    ):
        if ps.session_v2 is not None:
            continue
        if ps.session_type == "rest":
            skip("planned_sessions", ps.id, "rest day has no structure")
            continue
        try:
            ps.session_v2 = _convert_checked(
                ps.structure, kind=_kind(ps.session_type), notes=ps.notes)
            report["converted"]["planned_sessions"] += 1
        except Exception as e:  # noqa: BLE001 - reported, never raised
            skip("planned_sessions", ps.id, str(e))

    for w in session.query(Workout).filter(Workout.workout_date >= since):
        if w.session_v2 is not None:
            continue
        rows = session.query(WorkoutExercise).filter(WorkoutExercise.workout_id == w.id).all()
        kind = _kind(w.workout_type)
        if kind == "run" and not rows:
            skip("workouts", w.id, "run with no logged structure")
            continue
        if not rows and kind not in _STRENGTHISH and (w.workout_type or "").lower() != "strength":
            skip("workouts", w.id, f"{w.workout_type} has no logged exercises")
            continue
        try:
            # Notes-only strength workout -> sections: [] keeping its notes.
            w.session_v2 = _convert_checked(
                workout_legacy_exercises(rows) if rows else None,
                kind=kind, notes=getattr(w, "remarks", None))
            report["converted"]["workouts"] += 1
        except Exception as e:  # noqa: BLE001
            skip("workouts", w.id, str(e))

    for t in session.query(WorkoutTemplate):
        if t.session_v2 is not None:
            continue
        try:
            t.session_v2 = _convert_checked(t.exercises, kind=_kind(t.session_type))
            report["converted"]["workout_templates"] += 1
        except Exception as e:  # noqa: BLE001
            skip("workout_templates", t.id, str(e))

    if dry_run:
        session.rollback()
    else:
        session.commit()
    report["skipped_count"] = len(report["skipped"])
    return report
