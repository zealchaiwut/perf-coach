"""Same-week plan link for the review card. Numbers come from the match and TSS owners."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import PlannedSession, Race
from backend.services.plan_match_payload import is_missed_planned, planned_tss_estimates
from backend.services.plan_matching import (
    _duration_ratio,
    _planned_duration_seconds,
    _score,
    _types_compatible,
    planned_run_type,
    workout_run_type,
)
from backend.services.week_view import week_bounds


class PlanLinkConflict(Exception):
    def __init__(self, detail: str, status: int = 409):
        self.detail = detail
        self.status = status
        super().__init__(detail)


_DOW = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")


def _day_label(d: date) -> str:
    return f"{_DOW[d.weekday()]} {d.day}"


def _is_race_row(row, race_dates: set[date]) -> bool:
    if (getattr(row, "session_type", None) or "").lower() == "race":
        return True
    struct = row.structure if isinstance(getattr(row, "structure", None), dict) else {}
    if struct.get("race") or str(struct.get("run_subtype") or "").lower() == "race":
        return True
    return row.planned_date in race_dates


def _accepted(row) -> bool:
    if (getattr(row, "status", None) or "") == "draft":
        return False
    if (getattr(row, "plan_source", None) or "") == "draft":
        return False
    if (getattr(row, "session_type", None) or "").lower() == "rest":
        return False
    return True


def _offset_phrase(days: int) -> str:
    if days == 0:
        return "same day"
    n = abs(days)
    word = "day" if n == 1 else "days"
    return f"done {n} {word} " + ("early" if days < 0 else "late")


def _run_phrase(workout) -> str:
    km = getattr(workout, "distance_km", None)
    kind = (workout_run_type(workout) or "easy").replace("longrun", "long")
    dist = ""
    if km is not None:
        try:
            n = float(km)
            dist = f"{int(n) if n == int(n) else round(n, 1)} km "
        except (TypeError, ValueError):
            dist = ""
    return f"{dist}{kind} run".strip()


def _reason(row, workout, *, state: str, race: bool, suggested: bool, days: int) -> str:
    if race:
        return f"race day · not a match for a {_run_phrase(workout)}"
    if state == "done":
        return "already done · linked"
    if state == "linked_here":
        return "linked to this run" if days == 0 else _offset_phrase(days)
    if not _types_compatible(row, workout):
        return "different type"
    if suggested:
        base = "same type · nearest open day"
        return base if days == 0 else f"{base} · {_offset_phrase(days)}"
    return "same type" if days == 0 else f"same type · {_offset_phrase(days)}"


def _state(row, workout_id, today: date) -> str:
    mid = getattr(row, "matched_workout_id", None)
    if mid is not None and str(mid) == str(workout_id):
        return "linked_here"
    if mid is not None:
        return "done"
    if is_missed_planned(row, today):
        return "missed"
    return "planned"


def _excluded(row, workout_id) -> bool:
    return str(workout_id) in (getattr(row, "excluded_workout_ids", None) or [])


def _rows_for_span(session: Session, user_id, start: date, end: date) -> list:
    return (
        session.query(PlannedSession)
        .filter(
            PlannedSession.status != "draft",
            PlannedSession.user_id == user_id,
            PlannedSession.planned_date >= start,
            PlannedSession.planned_date <= end,
        )
        .order_by(PlannedSession.planned_date, PlannedSession.created_at)
        .all()
    )


def _race_dates(session: Session, user_id, start: date, end: date) -> set[date]:
    return {
        r.race_date
        for r in session.query(Race.race_date)
        .filter(Race.user_id == user_id, Race.race_date >= start, Race.race_date <= end)
        .all()
    }


def plan_link_options(
    session: Session,
    user_id,
    workout,
    *,
    today: Optional[date] = None,
    rows: Optional[list] = None,
    tss_by_id: Optional[dict] = None,
    race_dates: Optional[set[date]] = None,
) -> dict[str, Any]:
    """Options for the workout's Mon–Sun week. ``rows`` skips the query (bulk callers)."""
    from backend.utils.time import today_bangkok

    today = today or today_bangkok()
    ws, we = week_bounds(workout.workout_date)
    if rows is None:
        rows = _rows_for_span(session, user_id, ws, we)
    else:
        rows = [r for r in rows if ws <= r.planned_date <= we]
    rows = [r for r in rows if _accepted(r)]
    rows.sort(key=lambda r: (r.planned_date, str(getattr(r, "created_at", "") or ""), str(r.id)))
    if race_dates is None and session is not None:
        race_dates = _race_dates(session, user_id, ws, we)
    race_dates = race_dates or set()
    if tss_by_id is None and session is not None and rows:
        tss_by_id = planned_tss_estimates(session, rows)
    tss_by_id = tss_by_id or {}

    current = next((r for r in rows if str(getattr(r, "matched_workout_id", "") or "") == str(workout.id)), None)
    ranked = []
    for r in rows:
        if _is_race_row(r, race_dates):
            continue
        st = _state(r, workout.id, today)
        if st == "done" or not _types_compatible(r, workout) or _excluded(r, workout.id):
            continue
        ratio = _duration_ratio(_planned_duration_seconds(getattr(r, "structure", None)), workout)
        days = (workout.workout_date - r.planned_date).days
        ranked.append((
            _score(r, workout, ratio),
            -abs(days),
            -r.planned_date.toordinal(),
            r,
            days,
        ))
    ranked.sort(key=lambda t: (t[0], t[1], t[2]), reverse=True)
    suggested = current or (ranked[0][3] if ranked else None)
    suggested_id = str(suggested.id) if suggested is not None else None

    options = []
    for r in rows:
        race = _is_race_row(r, race_dates)
        st = _state(r, workout.id, today)
        days = (workout.workout_date - r.planned_date).days
        selectable = (not race) and st != "done"
        tss = tss_by_id.get(str(r.id))
        options.append({
            "planned_id": str(r.id),
            "date": r.planned_date.isoformat(),
            "day_label": _day_label(r.planned_date),
            "name": r.name or "",
            "session_type": r.session_type,
            "run_type": planned_run_type(r),
            "planned_tss": None if tss is None else int(round(float(tss))),
            "state": st,
            "selectable": selectable,
            "reason": _reason(r, workout, state=st, race=race, suggested=(suggested_id == str(r.id) and st != "linked_here"), days=days),
            "days_offset": days,
        })
    return {
        "week_start": ws.isoformat(),
        "week_end": we.isoformat(),
        "current_planned_id": str(current.id) if current is not None else None,
        "suggested_planned_id": suggested_id,
        "options": options,
    }


def plan_links_for(session: Session, user_id, workouts: list, today: date) -> dict:
    """One planned-session query and one race query for every week in ``workouts``."""
    if not workouts:
        return {}
    bounds = [week_bounds(w.workout_date) for w in workouts]
    start, end = min(b[0] for b in bounds), max(b[1] for b in bounds)
    rows = _rows_for_span(session, user_id, start, end)
    races = _race_dates(session, user_id, start, end)
    tss = planned_tss_estimates(session, rows) if rows else {}
    return {
        w.id: plan_link_options(session, user_id, w, today=today, rows=rows, tss_by_id=tss, race_dates=races)
        for w in workouts
    }


def link(session: Session, planned, workout) -> dict:
    """The body of POST /api/planned-sessions/{id}/match. The caller commits."""
    from backend.services.plan_match_apply import apply_planned_session_to_workout

    planned.matched_workout_id = workout.id
    planned.status = "done_manual"
    planned.updated_at = datetime.now(timezone.utc)
    kept = [x for x in (planned.excluded_workout_ids or []) if str(x) != str(workout.id)]
    planned.excluded_workout_ids = kept or None
    return apply_planned_session_to_workout(session, planned, workout)


def unlink(planned) -> None:
    """The body of POST /unmatch. The caller commits."""
    if planned.matched_workout_id is not None:
        planned.excluded_workout_ids = sorted(set(planned.excluded_workout_ids or []) | {str(planned.matched_workout_id)})
    planned.matched_workout_id = None
    planned.status = "planned"
    planned.short_reason = None
    planned.count_as_done = False
    planned.updated_at = datetime.now(timezone.utc)


def _current_link(session: Session, workout) -> Optional[Any]:
    return (
        session.query(PlannedSession)
        .filter(
            PlannedSession.status != "draft",
            PlannedSession.matched_workout_id == workout.id,
        )
        .first()
    )


def set_link(session: Session, user, workout, planned_id, today: date) -> dict:
    try:
        pid = planned_id if isinstance(planned_id, uuid.UUID) else uuid.UUID(str(planned_id))
    except (ValueError, AttributeError, TypeError):
        raise PlanLinkConflict("invalid planned_id", 400)
    planned = session.get(PlannedSession, pid)
    if planned is None or planned.user_id != getattr(user, "id", user):
        raise PlanLinkConflict("That plan belongs to someone else")
    ws, we = week_bounds(workout.workout_date)
    if planned.planned_date < ws or planned.planned_date > we:
        raise PlanLinkConflict("That session is in another week")
    opts = plan_link_options(session, getattr(user, "id", user), workout, today=today)
    opt = next((o for o in opts["options"] if o["planned_id"] == str(planned.id)), None)
    if opt is None or not opt["selectable"]:
        raise PlanLinkConflict("That session can't be linked")
    if planned.matched_workout_id is not None and str(planned.matched_workout_id) != str(workout.id):
        raise PlanLinkConflict("Already linked to another workout")
    current = _current_link(session, workout)
    if current is not None and str(current.id) != str(planned.id):
        unlink(current)
    return link(session, planned, workout)


def clear_link(session: Session, workout) -> None:
    current = _current_link(session, workout)
    if current is not None:
        unlink(current)


def apply_review_link(session: Session, user, workout, body: Optional[dict], today: date) -> Optional[dict]:
    """``keep`` only reviews. ``set`` links. ``none`` unlinks. A missing link is keep."""
    from backend.services.workout_review import mark_reviewed

    body = body or {}
    mode = body.get("link") or "keep"
    stats = None
    if mode == "set":
        stats = set_link(session, user, workout, body.get("planned_id"), today)
    elif mode == "none":
        clear_link(session, workout)
    elif mode != "keep":
        raise PlanLinkConflict("link must be keep, set or none", 422)
    mark_reviewed(session, workout)
    return stats
