"""#2108 drawer actions for moved / partial / missed / instead-of sessions.

Pure helpers (no DB): the wording and numbers the drawer shows before the user
confirms. Board: docs/revamp/mocks/v3/WeekScenarios.dc.html. Thresholds come
from plan_vs_done; TSS always counts what was done.
"""
from __future__ import annotations

from backend.utils.duration import format_duration

from datetime import date, timedelta
from typing import Any, Optional

from backend.services import plan_vs_done as pvd

SHORT_REASONS = ("tired", "time", "pain", "weather")
SKIP_REASONS = ("sick", "travel", "coach_changed", "other")


def _tss(v) -> int:
    try:
        return max(0, int(round(float(v))))
    except (TypeError, ValueError):
        return 0


def match_reason(planned, workout, run_type: Optional[str] = None) -> str:
    """'Matched by type (easy) and duration (38 vs 35 min), one day later.'"""
    parts = []
    if run_type:
        parts.append(f"type ({run_type})")
    secs = pvd.planned_total_seconds(planned)
    wsecs = getattr(workout, "duration_seconds", None)
    if secs and wsecs:
        parts.append(f"duration ({int(round(float(wsecs) / 60))} vs {int(round(secs / 60))} min)")
    days = (workout_day(workout) - planned.planned_date).days if workout_day(workout) else 0
    when = ("the same day" if days == 0 else
            f"{abs(days)} day{'s' if abs(days) != 1 else ''} {'later' if days > 0 else 'earlier'}")
    if days == 1:
        when = "one day later"
    elif days == -1:
        when = "one day earlier"
    head = "Matched by " + " and ".join(parts) if parts else "Matched"
    return f"{head}, {when}."


def workout_day(workout) -> Optional[date]:
    d = getattr(workout, "workout_date", None)
    return d if isinstance(d, date) else None


def partial_total(planned, workout, planned_tss: Optional[float], done_tss: Optional[float]) -> dict[str, Any]:
    """'35 of 60 min · 45 of 78 TSS' — TSS is what was done, never the plan."""
    psecs = pvd.planned_total_seconds(planned)
    wsecs = getattr(workout, "duration_seconds", None)
    done_min = int(round(float(wsecs) / 60)) if wsecs else 0
    plan_min = int(round(psecs / 60)) if psecs else None
    bits = []
    if plan_min is not None:
        bits.append(f"{format_duration(done_min)} of {format_duration(plan_min)}")
    if planned_tss is not None:
        bits.append(f"{_tss(done_tss)} of {_tss(planned_tss)} TSS")
    return {"done_min": done_min, "planned_min": plan_min, "done_tss": _tss(done_tss),
            "planned_tss": _tss(planned_tss) if planned_tss is not None else None, "text": " · ".join(bits)}


def day_loads(week_start: date, planned_by_day: dict[date, float], done_by_day: dict[date, float],
              days: int = 14) -> list[dict[str, Any]]:
    """Each day's load (done + still planned TSS) for the Move to… picker."""
    out = []
    for i in range(days):
        d = week_start + timedelta(days=i)
        load = _tss(planned_by_day.get(d, 0)) + _tss(done_by_day.get(d, 0))
        out.append({"date": d.isoformat(), "label": pvd.day_label(d), "tss": load})
    return out


def missed_effect(done_tss: int, target_tss: Optional[int], planned_tss: int, choice: str) -> str:
    """'Week effect: done 168 of 255 target · −15 TSS planned' before confirming."""
    tgt = f" of {target_tss} target" if target_tss else ""
    if choice == "log":
        return f"Week effect: done {done_tss}{tgt} · +{planned_tss} TSS once logged"
    if choice == "move":
        return f"Week effect: done {done_tss}{tgt} · {planned_tss} TSS planned moves to the day you pick"
    return f"Week effect: done {done_tss}{tgt} · −{planned_tss} TSS planned"
