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


def _workout_item(
    session: Session,
    w: Workout,
    prefs: Optional[UserPreferences],
    match: Optional[dict],
) -> dict[str, Any]:
    tss = session_tss(w, prefs=prefs, session=session).get("tss")
    kind = session_kind_for_workout(w)
    if match:
        source = match.get("source") or "coach"
    else:
        source = "unplanned"
    status = "done"
    return {
        "id": str(w.id),
        "kind": kind,
        "source": source,
        "who": who_label(kind=kind, source=source, status=status),
        "name": w.name or "Session",
        "tss": round(float(tss), 1) if tss is not None else None,
        "distance_km": float(w.distance_km) if w.distance_km is not None else None,
        "duration_min": round(w.duration_seconds / 60, 1) if w.duration_seconds else None,
        "status": status,
        "workout_id": str(w.id),
        "planned_id": None,
    }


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


def _planned_item(session: Session, row: PlannedSession, today: date) -> dict[str, Any]:
    st = planned_item_status(row, today)
    kind = _planned_kind(row.session_type)
    from backend.services.plan_match_payload import effective_plan_source_for_row

    src = effective_plan_source_for_row(row)
    skipped = st == "skipped"
    reason = getattr(row, "skip_reason", None) if skipped else None
    return {
        "id": f"plan:{row.id}",
        "kind": kind,
        "source": src,
        "who": who_label(kind=kind, source=src, status=st),
        "name": row.name or row.session_type.title(),
        "tss": None if skipped else planned_tss_estimate(session, row),
        "distance_km": None,
        "duration_min": None,
        "status": st,
        "skip_reason": reason,
        "skip_label": skip_label(reason) if skipped else None,
        "workout_id": str(row.matched_workout_id) if row.matched_workout_id else None,
        "planned_id": str(row.id),
    }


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

    prefs = session.query(UserPreferences).filter(UserPreferences.user_id == uid).first()
    workouts = (
        session.query(Workout)
        .filter(
            Workout.user_id == uid,
            Workout.workout_date >= grid_start,
            Workout.workout_date <= grid_end,
        )
        .all()
    )
    by_date: dict[str, list[Workout]] = {}
    wid_list = []
    for w in workouts:
        key = str(w.workout_date)
        by_date.setdefault(key, []).append(w)
        wid_list.append(w.id)

    from backend.services.plan_match_payload import plan_match_map

    match_map = plan_match_map(session, wid_list)

    planned_rows = (
        session.query(PlannedSession)
        .filter(
            PlannedSession.status != "draft",
            PlannedSession.user_id == uid,
            PlannedSession.planned_date >= grid_start,
            PlannedSession.planned_date <= grid_end,
        )
        .all()
    )
    planned_by_date: dict[str, list[PlannedSession]] = {}
    matched_ids = {w.id for w in workouts}
    for p in planned_rows:
        if p.matched_workout_id and p.matched_workout_id in matched_ids:
            continue
        st = planned_item_status(p, today)
        if st == "rest":
            continue
        if st == "done":
            continue
        key = str(p.planned_date)
        planned_by_date.setdefault(key, []).append(p)

    # #2090: Season races always show on their day (before and after the race).
    from backend.services.revamp_week_board import _season_race_items

    race_by_date = _season_race_items(session, uid, grid_start, grid_end)

    weeks: list[dict[str, Any]] = []
    matched_count = 0
    missed_count = 0
    month_tss = 0.0
    month_km = 0.0
    month_sessions = 0

    cursor = grid_start
    while cursor <= grid_end:
        week_start = normalize_week_start(cursor)
        week_days: list[dict[str, Any]] = []
        skipped_in_week = 0
        for offset in range(7):
            d = week_start + timedelta(days=offset)
            key = d.isoformat()
            items: list[dict[str, Any]] = []
            for w in by_date.get(key, []):
                items.append(_workout_item(session, w, prefs, match_map.get(str(w.id))))
                if match_map.get(str(w.id)):
                    matched_count += 1
                tss = session_tss(w, prefs=prefs, session=session).get("tss")
                if tss:
                    month_tss += float(tss)
                if w.distance_km:
                    month_km += float(w.distance_km)
                month_sessions += 1
            for p in planned_by_date.get(key, []):
                item = _planned_item(session, p, today)
                if item["status"] == "skipped":
                    # #2081: hidden unless the Show skipped toggle is on.
                    skipped_in_week += 1
                    if not include_skipped:
                        continue
                items.append(item)
                if is_missed_planned(p, today):
                    missed_count += 1
            race = race_by_date.get(key)
            if race and not any(it.get("kind") == "race" for it in items):
                items.append(race_month_item(race))
            if not items and any(
                pr.planned_date == d and (pr.session_type or "").lower() == "rest"
                for pr in planned_rows
            ):
                items.append(
                    {
                        "id": f"rest:{key}",
                        "kind": "rest",
                        "source": "coach",
                        "name": "Rest",
                        "tss": None,
                        "distance_km": None,
                        "duration_min": None,
                        "status": "rest",
                        "workout_id": None,
                        "planned_id": None,
                    }
                )
            week_days.append(
                {
                    "date": key,
                    "in_month": first <= d <= last,
                    "is_today": d == today,
                    "items": items,
                }
            )
        rollup = week_view(session, uid, week_start, today=today)
        states = {v["date"]: v["state"] for v in rollup.get("days") or []}
        for cell in week_days:
            cell["state"] = states.get(cell["date"])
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