"""Draft/plan-source helpers for the week board (P3-5).

#2112: the board payload itself is built by ``week_view.week_payload``; this
module no longer builds cards.
"""
from __future__ import annotations

from datetime import date

from backend.models import PlannedSession


def effective_plan_source(row: PlannedSession) -> str:
    ps = (getattr(row, "plan_source", None) or "user").strip().lower()
    if ps in ("coach", "support", "user", "draft", "mine"):
        return ps
    return "support"


def draft_allowed(row: PlannedSession, today: date) -> bool:
    """#2079: drafts never sit on past days and are never rest or race."""
    if row.planned_date < today:
        return False
    if (row.session_type or "") in ("rest", "race"):
        return False
    struct = row.structure if isinstance(row.structure, dict) else {}
    if struct.get("race") or struct.get("run_subtype") == "race":
        return False
    return True


def draft_rows_for_week(session, user_id, ws: date, we: date) -> list:
    """Draft rows in [ws, we] (the only place drafts are queried for the board)."""
    return (
        session.query(PlannedSession)
        .filter(PlannedSession.user_id == user_id, PlannedSession.status == "draft",
                PlannedSession.planned_date >= ws, PlannedSession.planned_date <= we)
        .order_by(PlannedSession.planned_date, PlannedSession.created_at)
        .all()
    )
