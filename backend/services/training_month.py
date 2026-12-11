"""Month board payload for revamp training log (P1-3)."""
from __future__ import annotations

import calendar
import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import PlannedSession, UserPreferences, Workout
from backend.services.plan_match_payload import (
    is_missed_planned,
    plan_kept_ratio,
    planned_item_status,
    planned_source,
    planned_tss_estimate,
    session_kind_for_workout,
    who_label,
)
from backend.services.session_tss import session_tss
from backend.services.training_load import estimate_historical_pace_and_tss, estimate_planned_session_metrics
from backend.services.weekly_rollup import normalize_week_start
from backend.services.week_view import week_view
from backend.utils.time import today_bangkok


def month_bounds(month: date) -> tuple[date, date]:
    """First and last calendar day in ``month`` (any day → that month)."""
    first = month.replace(day=1)
    _, last_day = calendar.monthrange(first.year, first.month)
    last = first.replace(day=last_day)
    return first, last


def grid_range(month: date) -> tuple[date, date]:
    """Monday before/at month start through Sunday after month end."""
    first, last = month_bounds(month)
    grid_start = first - timedelta(days=first.weekday())
    grid_end = last + timedelta(days=(6 - last.weekday()))
    return grid_start, grid_end


def _planned_kind(session_type: str) -> str:
    st = (session_type or "").lower()
    if st == "run":
        return "run"
    if st == "rest":
        return "rest"
    return st if st in ("strength", "mobility", "plyo") else "support"


SKIP_REASON_LABELS = {
    "sick": "sick",
    "travel": "travel",
    "coach_changed": "coach changed",
    "other": "other",
}


def skip_label(reason: Optional[str]) -> str:
    """'Skipped · sick' with a human reason label; 'Skipped' with no reason."""
    if not reason:
        return "Skipped"
    return "Skipped · " + SKIP_REASON_LABELS.get(reason, str(reason).replace("_", " "))


def _month_item(it: dict[str, Any]) -> dict[str, Any]:
    """#2112: the week_view card unchanged, plus the legacy ``who`` header label."""
    out = dict(it)
    kind = it["kind"]
    src = (it.get("workout_source") or ("unplanned" if it.get("unplanned") else it.get("plan_source"))
           if it["status"] == "done" else it.get("source"))
    out["who"] = "Race" if kind == "race" else who_label(kind=kind, source=src or "", status=it["status"])
    return out


def race_month_item(race: dict[str, Any]) -> dict[str, Any]:
    """#2090: month-grid card for a Season race (always shown, lime, with priority)."""
    return {
        "id": race["id"],
        "kind": "race",
        "source": "race",
        "who": "Race",
        "name": race["name"],
        "priority": race.get("priority"),
        "tss": race.get("estimated_tss"),
        "distance_km": race.get("distance_km"),
        "duration_min": None,
        "status": "planned",
        "workout_id": None,
        "planned_id": None,
        "race_id": race["id"].removeprefix("race-"),
    }


def _week_target_meta(rollup: dict, today: Optional[date] = None) -> dict:
    """Target bar helpers for the month WEEK column.

    ``on_target`` stays the original ±5% flag. ``tone`` is the WEEK-column
    colour: green within ±10% of target, red over that, yellow under it.
    ``fill_pct`` / ``target_pct`` are positions on a scale that leaves room
    past the target so the vertical tick at 334 is visible on over weeks.
    """
    actual = float(rollup.get("tss_total") or 0)
    target = rollup.get("target_tss")
    planned = rollup.get("planned_tss")
    if target is None and planned:
        target = float(planned) + actual if rollup.get("partial") else float(planned)
    if target is None or target <= 0:
        return {
            "target_tss": None, "delta": None, "on_target": None, "bar_pct": None,
            "tone": None, "fill_pct": None, "target_pct": None, "started": True,
        }
    target_f = float(target)
    ws = rollup.get("week_start")
    if today is not None and ws and str(ws) > today.isoformat():
        # #2056: a week that has not started shows "Target N" only -- never a deficit.
        return {
            "target_tss": round(target_f, 1), "delta": None, "on_target": None,
            "bar_pct": None, "tone": None, "fill_pct": None, "target_pct": None,
            "started": False,
        }
    delta = round(actual - target_f, 1)
    on_target = abs(delta) <= target_f * 0.05
    if abs(delta) <= target_f * 0.10:
        tone = "good"
    elif delta > 0:
        tone = "bad"
    else:
        tone = "warn"
    bar_pct = min(100, round((actual / target_f) * 100))
    scale = max(target_f * 1.25, actual, 1.0)
    fill_pct = min(100, round((actual / scale) * 100))
    target_pct = min(100, round((target_f / scale) * 100))
    return {
        "target_tss": round(target_f, 1),
        "delta": delta,
        "on_target": on_target,
        "bar_pct": bar_pct,
        "tone": tone,
        "fill_pct": fill_pct,
        "target_pct": target_pct,
        "started": True,
    }


def training_month(
    session: Session,
    user_id: uuid.UUID,
    month: date,
    *,
    today: Optional[date] = None,
    include_skipped: bool = False,
) -> dict[str, Any]:
    """Build month grid weeks Mon–Sun with P0-4 rollups per row."""
    today = today or today_bangkok()
    uid = uuid.UUID(str(user_id))
    first, last = month_bounds(month)
    grid_start, grid_end = grid_range(month)

    weeks: list[dict[str, Any]] = []
    matched_count = 0
    missed_count = 0
    month_tss = 0.0
    month_km = 0.0
    month_sessions = 0

    # #2112: every card comes from week_view (the one week builder); this only lays weeks on a grid.
    cursor = grid_start
    while cursor <= grid_end:
        week_start = normalize_week_start(cursor)
        rollup = week_view(session, uid, week_start, today=today)
        week_days: list[dict[str, Any]] = []
        skipped_in_week = 0
        for vd in rollup.get("days") or []:
            d = date.fromisoformat(vd["date"])
            items: list[dict[str, Any]] = []
            for it in vd.get("items") or []:
                if it["status"] == "skipped":
                    skipped_in_week += 1  # #2081: hidden unless the Show skipped toggle is on
                    if not include_skipped:
                        continue
                items.append(_month_item(it))
                if it["status"] == "done":
                    if it.get("planned_id"):
                        matched_count += 1
                    month_tss += float(it.get("tss") or 0)
                    month_km += float(it.get("distance_km") or 0)
                    month_sessions += 1
                elif it["status"] == "missed":
                    missed_count += 1
            if not items and vd["state"] == "rest" and vd.get("rest_row"):
                items.append(
                    {
                        "id": f"rest:{vd['date']}", "kind": "rest", "source": "coach", "name": "Rest",
                        "tss": None, "distance_km": None, "duration_min": None, "status": "rest",
                        "workout_id": None, "planned_id": None,
                    }
                )
            week_days.append(
                {
                    "date": vd["date"],
                    "in_month": first <= d <= last,
                    "is_today": d == today,
                    "items": items,
                    "ghosts": vd.get("ghosts") or [],
                    "state": vd["state"],
                }
            )
        weeks.append({
            "week_start": week_start.isoformat(),
            "days": week_days,
            "rollup": rollup,
            "target_meta": _week_target_meta(rollup, today),
            "skipped_count": skipped_in_week,
        })
        cursor = week_start + timedelta(days=7)

    plan_kept = plan_kept_ratio(matched_count, missed_count)
    return {
        "month": first.strftime("%Y-%m"),
        "grid_start": grid_start.isoformat(),
        "grid_end": grid_end.isoformat(),
        "weeks": weeks,
        "summary": {
            "tss_total": round(month_tss, 1),
            "distance_km": round(month_km, 1),
            "session_count": month_sessions,
            "plan_kept": plan_kept,
            "plan_kept_label": (
                f"{matched_count} of {matched_count + missed_count}"
                if matched_count + missed_count > 0
                else None
            ),
        },
    }