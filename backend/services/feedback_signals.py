"""T-6 feedback signals: one function collects the week's signals, the spec table turns them into adjustments.

Spec: docs/revamp/specs/drafting-v2-spec.md ("Feedback rules"). Signals collect during the week and apply ONLY when the
next week is drafted; the current week never changes automatically. A pain note raises a notice on the Week board
(with Clear) instead. Rules live in ``session_builder.feedback_rules``; this module owns collection, the notice and Clear.
No LLM, no numbers computed in JS.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from backend.services import athlete_profile as ap

NOTICE_DAYS = 28  # same window the athlete profile reads reviewed runs from


def _after(ts: Optional[datetime], cleared: Optional[datetime]) -> bool:
    if cleared is None or ts is None:
        return True
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    c = cleared if cleared.tzinfo else cleared.replace(tzinfo=timezone.utc)
    return ts > c


def pain_texts(runs, checkin, cleared_at: Optional[datetime]) -> list[tuple[str, Optional[str]]]:
    """(origin, text) pairs for ap.pain_flags: reviewed run remarks (newest first) and the check-in note.
    Notes older than ``cleared_at`` are ignored. Origin reads like "Sat review" for the per-slot reason."""
    out: list[tuple[str, Optional[str]]] = []
    for w in runs:
        if w.remarks and w.reviewed_at is not None and _after(w.reviewed_at, cleared_at):
            out.append((f"{w.workout_date.strftime('%a')} review", w.remarks))
    if checkin is not None and checkin.note and _after(checkin.updated_at or checkin.created_at, cleared_at):
        out.append(("check-in", checkin.note))
    soreness = getattr(checkin, "soreness", None) if checkin is not None else None
    if isinstance(soreness, list) and _after(checkin.updated_at or checkin.created_at, cleared_at):
        for s in soreness:
            if isinstance(s, dict) and s.get("area") and s.get("severity") in ("light", "real"):
                out.append(("check-in", f"{'pain' if s['severity'] == 'real' else 'tight'} {s['area']}"))
    return out


def collect_signals(profile: dict[str, Any], history: list[dict], tsb: Optional[float]) -> dict[str, Any]:
    """The one collector: reviews (RPE vs plan, execution, run type corrections, note keywords), the check-in
    (feet, sleep, motivation, soreness) and load (TSB). Pure over what layer 2 already loaded."""
    inputs = (profile or {}).get("inputs") or {}
    return {"history": history or [], "checkin": inputs.get("checkin"),
            "pain_flags": inputs.get("pain_flags") or [], "tsb": tsb}


def adjustments(profile: dict[str, Any], history: list[dict], tsb: Optional[float]) -> dict[str, Any]:
    """Signals -> the spec table (session_builder.feedback_rules)."""
    from backend.services import session_builder

    s = collect_signals(profile, history, tsb)
    return session_builder.feedback_rules(s["history"], checkin=s["checkin"], pain_flags=s["pain_flags"], tsb=s["tsb"])


def pain_notice(db, user_id: uuid.UUID, today: date) -> dict[str, Any]:
    """The Week board notice: active pain flags from uncleared notes. Three queries, none in a loop."""
    from backend.models import UserPreferences, WeeklyCheckIn, Workout

    prefs = db.query(UserPreferences.pain_cleared_at).filter(UserPreferences.user_id == user_id).first()
    cleared = prefs[0] if prefs else None
    runs = (db.query(Workout).filter(Workout.user_id == user_id, Workout.workout_type == "run",
                                     Workout.workout_date >= today - timedelta(days=NOTICE_DAYS),
                                     Workout.workout_date <= today, Workout.remarks.isnot(None),
                                     Workout.reviewed_at.isnot(None))
            .order_by(Workout.workout_date.desc()).all())
    ci = (db.query(WeeklyCheckIn).filter(WeeklyCheckIn.user_id == user_id)
          .order_by(WeeklyCheckIn.week_start.desc()).first())
    flags = ap.pain_flags(pain_texts(runs, ci, cleared))
    if not flags:
        return {"active": False, "flags": [], "text": None}
    f = flags[0]
    return {"active": True, "flags": flags, "text": f"Check this: {f['area']} note on {f['origin']}"}


def clear_pain_notice(db, user_id: uuid.UUID, now: Optional[datetime] = None) -> None:
    """Clear: notes up to now stop raising the notice and stop adjusting drafts."""
    from backend.models import UserPreferences
    from backend.services import home_cache

    prefs = db.query(UserPreferences).filter(UserPreferences.user_id == user_id).first()
    if prefs is None:
        prefs = UserPreferences(user_id=user_id)
        db.add(prefs)
    prefs.pain_cleared_at = now or datetime.now(timezone.utc)
    db.commit()
    home_cache.invalidate(user_id)
