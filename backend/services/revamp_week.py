"""Combined Plan-tab payload: one session, one shared context (#1927)."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import PlannedSession, Race
from backend.services.radar_cache import DERIVED_RADAR_KEY
from backend.services.revamp_load_plan import (
    empty_generic_road,
    generic_week_load,
    revamp_week_load,
    road_to_chart,
)
from backend.services.revamp_plan_settings import plan_context
from backend.services.week_view import week_payload as week_board
from backend.services.week_view import week_view
from backend.services.weekly_rollup import normalize_week_start
from backend.utils.time import today_bangkok

ALLOWED_SECTIONS = (
    "board",
    "week_load",
    "road",
    "warnings",
    "rail",
    "upcoming_races",
)

RACE_WEEK_NOTE = (
    "Weekly training target excludes race-day load; race TSS is counted separately."
)
EMPTY_WARNINGS = {
    "layout_error": None,
    "clashes": [],
    "race_week_note": RACE_WEEK_NOTE,
}


class UnknownSectionError(ValueError):
    def __init__(self, unknown: list[str]):
        self.unknown = unknown
        self.allowed = list(ALLOWED_SECTIONS)
        super().__init__(f"unknown section(s): {', '.join(unknown)}")


def parse_sections(raw: Optional[str]) -> list[str]:
    if raw is None or not str(raw).strip():
        return list(ALLOWED_SECTIONS)
    parts = [p.strip() for p in str(raw).split(",") if p.strip()]
    unknown = [p for p in parts if p not in ALLOWED_SECTIONS]
    if unknown:
        raise UnknownSectionError(unknown)
    seen: list[str] = []
    for p in parts:
        if p not in seen:
            seen.append(p)
    return seen


def peek_focus_label(session: Session, user_id: uuid.UUID, as_of: date) -> Optional[str]:
    """Radar cache only — never computes the radar (#1927)."""
    from backend.services.derived_cache import derived_signature
    from backend.services.summary_cache_store import summary_cache_get

    sig = derived_signature(session, user_id, as_of)
    cached = summary_cache_get(user_id, DERIVED_RADAR_KEY, sig)
    if not isinstance(cached, dict):
        return None
    for axis in cached.get("axes") or []:
        if axis.get("focus"):
            return axis.get("label") or axis.get("axis")
    return None


def upcoming_races_section(session: Session, user_id: uuid.UUID, today: date) -> list[dict[str, Any]]:
    rows = (
        session.query(Race)
        .filter(
            Race.user_id == user_id,
            Race.status == "planned",
            Race.race_date >= today,
        )
        .order_by(Race.race_date)
        .limit(2)
        .all()
    )
    return [
        {"name": r.name, "race_date": r.race_date.isoformat(), "priority": r.priority}
        for r in rows
    ]


def _skip_warnings(session: Session, user_id: uuid.UUID, today: date, ctx: Optional[dict[str, Any]]) -> bool:
    if ctx is not None:
        return False
    recent = (
        session.query(Race.id)
        .filter(
            Race.user_id == user_id,
            Race.race_date >= today - timedelta(days=14),
            Race.status.in_(("planned", "done")),
        )
        .first()
    )
    return recent is None


def rail_section(
    session: Session,
    user_id: uuid.UUID,
    today: date,
    *,
    focus_label: Optional[str],
) -> dict[str, Any]:
    rows = (
        session.query(PlannedSession)
        .filter(
            PlannedSession.status != "draft",
            PlannedSession.user_id == user_id,
            PlannedSession.planned_date >= today,
            PlannedSession.status.notin_(("skipped", "missed", "missed_auto", "missed_manual")),
        )
        .order_by(PlannedSession.planned_date, PlannedSession.created_at)
        .limit(24)
        .all()
    )
    next_up: list[dict[str, Any]] = []
    coach_imported = False
    for row in rows:
        src = (row.plan_source or "user").lower()
        if src == "coach":
            coach_imported = True
        if len(next_up) < 3:
            next_up.append(
                {
                    "name": row.name or "Session",
                    "date": row.planned_date.isoformat(),
                    "kind": row.session_type,
                    "plan_source": row.plan_source or "user",
                }
            )
    return {
        "next_up": next_up,
        "coach_imported": coach_imported,
        "focus_label": focus_label,
    }


def prev_week_compare(view: dict) -> dict[str, Any]:
    """Last week's logged TSS and distance, already on the week view."""
    try:
        tss = int(round(float(view.get("tss_total") or 0)))
    except (TypeError, ValueError):
        tss = 0
    try:
        km = round(float(view.get("distance_km") or 0), 1)
    except (TypeError, ValueError):
        km = 0.0
    return {"tss": tss, "km": km}


def build_revamp_week(
    session: Session,
    user_id: uuid.UUID,
    *,
    week_start: date,
    sections: Optional[list[str]] = None,
    today: Optional[date] = None,
    include_skipped: bool = False,
) -> dict[str, Any]:
    today = today or today_bangkok()
    ws = normalize_week_start(week_start)
    wanted = list(sections or ALLOWED_SECTIONS)
    uid = uuid.UUID(str(user_id))
    ctx = plan_context(session, uid, today=today)
    chronic = None if ctx is None else ctx.get("chronic_baseline")
    out: dict[str, Any] = {"week_start": ws.isoformat()}

    if "board" in wanted:
        out["board"] = week_board(uid, ws, session=session, today=today, include_skipped=include_skipped)
        from backend.services.checkin_next_week import checkin_line

        out["checkin_line"] = checkin_line(session, uid, ws)  # one query; None when no check-in drove this draft

        from backend.services.feedback_signals import pain_notice

        out["pain_notice"] = pain_notice(session, uid, today)  # T-6: notice only, this week never changes

        from backend.services.weekly_targets import weekly_targets_status

        out["weekly_targets"] = weekly_targets_status(session, uid, ws)  # V-3: None outside base weeks
        from backend.services.weight_guard import maintenance_week

        out["maintenance_week"] = maintenance_week(session, uid, ws)  # V-4: peak / taper / race weeks, feature on
    if "week_load" in wanted:
        load = revamp_week_load(uid, ws, session=session, today=today, ctx=ctx)
        if load is None:
            load = generic_week_load(uid, ws, session=session, today=today, chronic=chronic)
        from backend.services.v3_load_plan import weekly_target as v3_weekly_target

        wt = v3_weekly_target(session, uid, ws)
        if wt is not None:
            load = dict(load or {})
            load["target_tss"] = wt["target_tss"]
            race_tss = wt["race_tss"]
            if load.get("race_tss"):  # one source: live race estimate from the week rollup
                race_tss = load["race_tss"]
            race_tss = max(0, int(round(float(race_tss or 0))))
            load["race_tss"] = race_tss
            load["phase"] = wt.get("phase") or load.get("phase")
            from backend.services.v3_load_plan import live_phase_label

            load["phase_label"] = live_phase_label(session, uid, ws, today=today) or wt.get("phase_label")
            if race_tss:
                load["race_note"] = f"+ race {race_tss}"
        if isinstance(load, dict):
            prev = week_view(session, uid, ws - timedelta(days=7), today=today)
            load["prev_week"] = prev_week_compare(prev)
        out["week_load"] = load
    if "road" in wanted:
        if ctx is None:
            out["road"] = empty_generic_road(chronic)
        else:
            out["road"] = road_to_chart(uid, session=session, today=today, ctx=ctx)
    if "warnings" in wanted:
        if _skip_warnings(session, uid, today, ctx):
            out["warnings"] = dict(EMPTY_WARNINGS)
        else:
            from backend.services.plan_warnings import revamp_warnings_payload

            out["warnings"] = revamp_warnings_payload(session, uid, today=today, ctx=ctx)
    if "rail" in wanted:
        focus = peek_focus_label(session, uid, today)
        out["rail"] = rail_section(session, uid, today, focus_label=focus)
    if "upcoming_races" in wanted:
        out["upcoming_races"] = upcoming_races_section(session, uid, today)
    return out


def road_column_for_week(road: Optional[dict[str, Any]], week_start: date) -> Optional[dict[str, Any]]:
    """One `road.columns[]` item for the affected week (#1929)."""
    if not road:
        return None
    key = normalize_week_start(week_start).isoformat()
    for col in road.get("columns") or []:
        if col.get("week_start") == key:
            return col
    return None


def mutation_sections(
    session: Session,
    user_id: uuid.UUID,
    *,
    week_start: date,
    today: Optional[date] = None,
) -> dict[str, Any]:
    """Board + load + current-week road column + warnings after a Plan write."""
    full = build_revamp_week(
        session,
        user_id,
        week_start=week_start,
        sections=["board", "week_load", "road", "warnings"],
        today=today,
    )
    return {
        "board": full.get("board"),
        "week_load": full.get("week_load"),
        "road_column": road_column_for_week(full.get("road"), week_start),
        "warnings": full.get("warnings"),
    }


def wants_sections(return_mode: Optional[str]) -> bool:
    return (return_mode or "").strip().lower() == "sections"
