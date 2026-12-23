"""#2334 session priority ("Add to plan"): one ladder session per user that takes the first quality place.

Stored per user as (slot, step, target). ``target_week`` None = the next draft of any week; a date = that week
only. ``week_slots.with_priority`` does the placement; this module owns the life of the row:

* added      set_priority()
* drafted    stays: the draft carries it, the row is untouched
* discarded  stays: discarding drafts never touches it, so the next draft brings it back
* kept/done  ended_by_session(): a kept, coach or done session with that slot and step ends it (end_if_kept)
* undone     clear_priority()
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import PlannedSession, SessionPriority
from backend.services import ladder_state, week_slots
from backend.utils.time import today_bangkok


class PriorityRefused(ValueError):
    """The change cannot be made; ``offer`` names what to do instead (e.g. next_draft)."""

    def __init__(self, reason: str, offer: Optional[str] = None):
        super().__init__(reason)
        self.reason, self.offer = reason, offer


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def validate(slot: Any, step: Any) -> tuple[str, str]:
    if slot not in ladder_state.LADDER_SLOTS:
        raise ValueError(f"slot must be one of {list(ladder_state.LADDER_SLOTS)}")
    if step not in ladder_state.step_ids(slot):
        raise ValueError(f"step must be one of {ladder_state.step_ids(slot)}")
    return slot, step


def as_dict(row: Optional[SessionPriority]) -> Optional[dict[str, Any]]:
    if row is None:
        return None
    return {"slot": row.slot, "step": row.step,
            "target_week": row.target_week.isoformat() if row.target_week else None}


def get_priority(db: Session, user_id: uuid.UUID) -> Optional[SessionPriority]:
    return db.get(SessionPriority, user_id)


def set_priority(db: Session, user_id: uuid.UUID, slot: str, step: str,
                 target_week: Optional[date] = None) -> dict[str, Any]:
    slot, step = validate(slot, step)
    row = db.get(SessionPriority, user_id)
    if row is None:
        row = SessionPriority(user_id=user_id, slot=slot, step=step, target_week=target_week)
        db.add(row)
    else:
        row.slot, row.step, row.target_week = slot, step, target_week
    db.flush()
    return as_dict(row)


def clear_priority(db: Session, user_id: uuid.UUID) -> bool:
    row = db.get(SessionPriority, user_id)
    if row is None:
        return False
    db.delete(row)
    db.flush()
    return True


def _slot_of(r: PlannedSession) -> tuple[Optional[str], Optional[str]]:
    v2 = r.session_v2 if isinstance(r.session_v2, dict) else {}
    st = r.structure if isinstance(r.structure, dict) else {}
    return (v2.get("slot") or st.get("slot"), v2.get("ladder_step") or st.get("ladder_step"))


def ended_by_session(db: Session, user_id: uuid.UUID, row: SessionPriority) -> bool:
    """A kept, coach or done session (not a draft) with the priority's slot and step exists from its start on."""
    from backend.services.week_draft import _is_user_kept

    since = row.target_week or (row.created_at.date() if getattr(row, "created_at", None) else today_bangkok())
    for r in (db.query(PlannedSession)
              .filter(PlannedSession.user_id == user_id, PlannedSession.planned_date >= since).all()):
        if (r.plan_source or "") == "draft":
            continue
        if not ((r.plan_source or "") == "coach" or _is_user_kept(r)):
            continue
        if _slot_of(r) == (row.slot, row.step):
            return True
    return False


def end_if_kept(db: Session, user_id: uuid.UUID) -> bool:
    row = get_priority(db, user_id)
    if row is not None and ended_by_session(db, user_id, row):
        return clear_priority(db, user_id)
    return False


def active_priority(db: Session, user_id: uuid.UUID, ws: date) -> Optional[dict[str, Any]]:
    """The priority that applies to the week of ``ws`` (None when none, other week, or already kept / done)."""
    row = get_priority(db, user_id)
    if row is None:
        return None
    if row.target_week is not None and row.target_week != _monday(ws):
        return None
    if ended_by_session(db, user_id, row):
        return None
    return as_dict(row)


def waiting_note(slot: str, step: str, why: str) -> str:
    return f"{step} {week_slots.SLOT_TITLE.get(slot, slot)} is waiting · {why}"


def propose_for_week(db: Session, user_id: uuid.UUID, ws: date, slot: str, step: str) -> dict[str, Any]:
    """"This week": draft the priority session into ``ws``. It replaces a drafted quality session, never a kept,
    coach or done one. When no place is left (only kept sessions hold the quality places, or the phase allows
    none) nothing changes and PriorityRefused offers the next draft instead."""
    from backend.services import week_draft as wd

    slot, step = validate(slot, step)
    prio = {"slot": slot, "step": step, "target_week": ws.isoformat()}
    prev = wd.preview_week(db, user_id, ws, priority=prio)
    spec = next((s for s in prev["sessions"] if (s["structure"] or {}).get("slot") == slot
                 and (s["structure"] or {}).get("ladder_step") == step), None)
    if spec is None:
        why = next((n for n in prev["draft_notes"] if "is waiting" in n), None)
        if why is None:
            why = "Every quality place this week is a kept, coach or done session"
        raise PriorityRefused(why.split(" · ", 1)[-1] if " · " in why else why, offer="next_draft")
    day = date.fromisoformat(str(spec["planned_date"])[:10])
    taken = (db.query(PlannedSession)
             .filter(PlannedSession.user_id == user_id, PlannedSession.planned_date == day).all())
    if any((r.plan_source or "") != "draft" for r in taken):
        raise PriorityRefused("That day already has a kept session", offer="next_draft")
    spec = dict(spec)
    spec["planned_date"] = day
    wd.persist_draft(db, user_id, [spec], keep_user=True, replace_coach=True)
    # one place per quality: a drafted quality session beyond the week's maximum makes way for the new one
    from backend.services.week_slots import quality_count

    drafted = [r for r in (db.query(PlannedSession)
                           .filter(PlannedSession.user_id == user_id, PlannedSession.planned_date >= ws,
                                   PlannedSession.planned_date <= ws + timedelta(days=6),
                                   PlannedSession.plan_source == "draft").all())
               if _slot_of(r)[0] in ladder_state.LADDER_SLOTS]
    limit = max(1, quality_count(prev["phase"], float(prev["training_tss"])))
    for r in sorted(drafted, key=lambda r: r.planned_date, reverse=True):
        if len(drafted) <= limit:
            break
        if r.planned_date != day:
            db.delete(r)
            drafted.remove(r)
    row = set_priority(db, user_id, slot, step, target_week=ws)
    db.flush()
    return {"proposed": True, "priority": row, "date": day.isoformat(), "week_start": ws.isoformat()}


def this_week_option(db: Session, user_id: uuid.UUID, ws: date, slot: str, step: str) -> dict[str, Any]:
    """#2336 the "This week" row of the Add to plan popover, without changing anything: ``available``, what it
    ``replaces`` (a drafted quality session) and, when not possible, the plain ``reason``. Same rules as
    propose_for_week, which does the real change."""
    from backend.services import week_draft as wd
    from backend.services.week_slots import quality_count

    slot, step = validate(slot, step)
    prev = wd.preview_week(db, user_id, ws, priority={"slot": slot, "step": step, "target_week": ws.isoformat()})
    spec = next((s for s in prev["sessions"] if (s["structure"] or {}).get("slot") == slot
                 and (s["structure"] or {}).get("ladder_step") == step), None)
    if spec is None:
        why = next((n for n in prev["draft_notes"] if "is waiting" in n), None)
        why = (why.split(" · ", 1)[-1] if why and " · " in why else why) or "Every quality place this week is a kept, coach or done session"
        return {"available": False, "replaces": None, "reason": why, "week_start": ws.isoformat()}
    day = date.fromisoformat(str(spec["planned_date"])[:10])
    rows = (db.query(PlannedSession).filter(PlannedSession.user_id == user_id, PlannedSession.planned_date >= ws,
                                            PlannedSession.planned_date <= ws + timedelta(days=6)).all())
    if any(r.planned_date == day and (r.plan_source or "") != "draft" for r in rows):
        return {"available": False, "replaces": None, "reason": "That day already has a kept session",
                "week_start": ws.isoformat()}
    drafted = sorted((r for r in rows if (r.plan_source or "") == "draft" and _slot_of(r)[0] in ladder_state.LADDER_SLOTS),
                     key=lambda r: r.planned_date)
    on_day = next((r for r in drafted if r.planned_date == day), None)
    limit = max(1, quality_count(prev["phase"], float(prev["training_tss"])))
    victim = on_day or (drafted[-1] if len(drafted) >= limit and drafted else None)
    replaces = None
    if victim is not None:
        replaces = {"date": victim.planned_date.isoformat(), "title": getattr(victim, "title", None) or getattr(victim, "name", None) or "Quality session",
                    "label": f"{victim.planned_date.strftime('%a')} {victim.planned_date.day}"}
    return {"available": True, "replaces": replaces, "reason": None, "date": day.isoformat(), "week_start": ws.isoformat()}
