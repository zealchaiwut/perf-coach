"""plan_matching.py — match planned_sessions against reconciled workouts.

This is the planned_session→workout matcher for the new Plan tab. It is
SEPARATE from reconcile.py (which merges raw Strava/Stryd activities into the
``workouts`` truth table). Here we compare a user's hand-entered
``planned_sessions`` against those already-reconciled ``workouts`` and set a
reconciliation status per planned session.

Link-only for identity: we set ``planned_sessions.matched_workout_id`` →
``workouts.id``. For strength/plyo matches to empty *manual* rows,
``plan_match_apply`` stamps planned ``target_tss`` and exercise rows.
Synced Strava/Stryd rows keep their duration and are not filled from the plan.

Thresholds are a documented FIRST PASS (see docs/calculations/plan-matching.md),
tunable later — keep the constants here as the single source of truth.
"""
from __future__ import annotations

import uuid as _uuid
from datetime import date as _date, datetime as _datetime, timedelta as _timedelta, timezone as _timezone

from sqlalchemy.orm import Session as _Session
from backend.utils.time import today_bangkok

# ── Tunable thresholds (documented in docs/calculations/plan-matching.md) ──────
DAY_WINDOW = 1            # candidate workouts within ±1 day of planned_date
DURATION_AUTO = 0.20      # ±20% duration → high-confidence (done_auto)
DURATION_REVIEW = 0.40    # ±40% duration → still a review candidate (else drop)

_RUN_TYPES = {"run"}


def _now():
    return _datetime.now(_timezone.utc)


def _planned_duration_seconds(structure) -> int | None:
    """Best-effort planned duration (seconds) from a run/strength structure.

    Runs: sum block ``duration_min`` (× ``repeat`` when present, + rest × (repeat-1)).
    Strength/plyo: no reliable duration in the exercise schema → None.
    Returns None when nothing usable is present.
    """
    if not structure or not isinstance(structure, dict):
        return None
    blocks = structure.get("blocks")
    if not isinstance(blocks, list):
        return None
    total = 0.0
    saw = False
    for b in blocks:
        if not isinstance(b, dict):
            continue
        dur = b.get("duration_min")
        if dur is None:
            continue
        try:
            dur = float(dur)
        except (TypeError, ValueError):
            continue
        repeat = b.get("repeat")
        try:
            repeat = int(repeat) if repeat is not None else 1
        except (TypeError, ValueError):
            repeat = 1
        repeat = max(1, repeat)
        rest = b.get("rest_min")
        try:
            rest = float(rest) if rest is not None else 0.0
        except (TypeError, ValueError):
            rest = 0.0
        total += dur * repeat + rest * max(0, repeat - 1)
        saw = True
    if not saw:
        return None
    return int(round(total * 60))


def _is_run_workout(workout) -> bool:
    return (workout.workout_type or "").lower() == "run"


def _type_family_matches(session_type: str, workout) -> bool:
    """planned run ↔ run-family workout; planned strength/plyo ↔ non-run workout."""
    st = (session_type or "").lower()
    if st == "run":
        return _is_run_workout(workout)
    if st in ("strength", "plyo"):
        return not _is_run_workout(workout)
    return False


def _duration_ratio(planned_secs: int | None, workout) -> float | None:
    """abs relative duration diff, or None when planned duration is unknown."""
    if not planned_secs or planned_secs <= 0:
        return None
    actual = workout.duration_seconds
    if not actual or actual <= 0:
        return None
    return abs(actual - planned_secs) / float(planned_secs)


def _is_synced_source(workout) -> bool:
    return (getattr(workout, "source", None) or "").lower() in ("strava", "stryd")


def _locked_status(status: str | None) -> bool:
    return (status or "") in ("done_auto", "done_manual", "missed_manual", "missed", "skipped")


def _clear_plan_stamped_tss(workout) -> None:
    """Drop TSS the matcher stamped onto an empty Strava/Stryd strength row."""
    if workout is None or not _is_synced_source(workout):
        return
    if (getattr(workout, "tss_source", None) or "") != "manual":
        return
    workout.tss = None
    workout.tss_source = None


def _candidate_buckets(planned, workouts, claimed) -> tuple[list, list]:
    st = (planned.session_type or "").lower()
    planned_secs = _planned_duration_seconds(planned.structure)
    same_day, off_day = [], []
    for w in workouts:
        if w.id in claimed:
            continue
        if not _type_family_matches(st, w):
            continue
        if w.workout_date is None or planned.planned_date is None:
            continue
        delta = abs((w.workout_date - planned.planned_date).days)
        if delta > DAY_WINDOW:
            continue
        ratio = _duration_ratio(planned_secs, w)
        if ratio is not None and ratio > DURATION_REVIEW:
            continue
        (same_day if delta == 0 else off_day).append((w, ratio))
    return same_day, off_day


def _decide_match(same_day, off_day, *, allow_off_day: bool, planned_date, today):
    """Return (status, workout_id_or_None). None status = leave this slot for a later pass."""
    if len(same_day) == 1:
        w, ratio = same_day[0]
        if ratio is None or ratio <= DURATION_AUTO:
            return "done_auto", w.id
        return "needs_review", None
    if len(same_day) >= 2:
        best = min(
            same_day,
            key=lambda pair: pair[1] if pair[1] is not None else DURATION_REVIEW + 1,
        )
        w, ratio = best
        if ratio is None or ratio <= DURATION_AUTO:
            return "done_auto", w.id
        if ratio <= DURATION_REVIEW:
            return "needs_review", None
        if not allow_off_day:
            return None, None
        return "needs_review", None
    if not allow_off_day:
        return None, None
    if len(off_day) == 1:
        w, ratio = off_day[0]
        if ratio is None or ratio <= DURATION_AUTO:
            return "done_auto", w.id
        return "needs_review", None
    if off_day:
        return "needs_review", None
    if planned_date is not None and today > planned_date:
        return "missed_auto", None
    return None, None


def review_candidates(session: _Session, user_id, planned) -> list:
    """Candidate workouts for a needs_review planned session — the ±1-day,
    type-family, ≤±40% pool the matcher used, excluding workouts already claimed
    by another session's match. Returns [] for non-review or rest sessions.

    Used by the GET bundle so the UI can offer a confirm list even when the
    candidate is on an adjacent day (the ghost logic only surfaces same-day
    unmatched workouts).
    """
    from backend.models import PlannedSession, Workout

    st = (planned.session_type or "").lower()
    if st == "rest" or planned.planned_date is None:
        return []

    uid = user_id if isinstance(user_id, _uuid.UUID) else _uuid.UUID(str(user_id))
    lo = planned.planned_date - _timedelta(days=DAY_WINDOW)
    hi = planned.planned_date + _timedelta(days=DAY_WINDOW)

    # Workouts already claimed by any resolved match are off the table.
    claimed = {
        r.matched_workout_id
        for r in session.query(PlannedSession)
        .filter(PlannedSession.user_id == uid, PlannedSession.matched_workout_id.isnot(None))
        .all()
    }
    planned_secs = _planned_duration_seconds(planned.structure)
    out = []
    for w in (
        session.query(Workout)
        .filter(Workout.user_id == uid, Workout.workout_date >= lo, Workout.workout_date <= hi)
        .all()
    ):
        if w.id in claimed:
            continue
        if not _type_family_matches(st, w):
            continue
        ratio = _duration_ratio(planned_secs, w)
        if ratio is not None and ratio > DURATION_REVIEW:
            continue
        out.append(w)
    return out


def reconcile_user(session: _Session, user_id) -> dict:
    """Run the matcher for one user against their reconciled workouts.

    Idempotent: never overwrites a ``done_manual`` link or an existing
    ``done_auto`` link; only fills ``planned`` / ``missed_auto`` /
    ``needs_review`` slots. ``missed_manual`` is excluded from sweeps.
    A user unmatch/miss is respected until the underlying data changes.

    Same-day slots are filled first so a Tuesday lift ticks Tuesday, not
    Monday. Leftover ±1-day candidates still auto-match when that day's own
    same-family slot is empty. Yesterday with no remaining candidate →
    ``missed_auto``. A workout matched a day off still resolves to
    done_auto/review (never missed).

    Returns ``{"updated": n, "statuses": {status: count}}``.
    """
    from backend.models import PlannedSession, Workout

    uid = user_id if isinstance(user_id, _uuid.UUID) else _uuid.UUID(str(user_id))
    today = today_bangkok()

    planned = (
        session.query(PlannedSession)
        .filter(PlannedSession.user_id == uid)
        .filter(PlannedSession.session_type != "mobility")
        .filter(PlannedSession.status != "skipped")
        .all()
    )
    if not planned:
        return {"updated": 0, "statuses": {}}

    dates = [p.planned_date for p in planned if p.planned_date is not None]
    if not dates:
        return {"updated": 0, "statuses": {}}
    lo = min(dates) - _timedelta(days=DAY_WINDOW)
    hi = max(dates) + _timedelta(days=DAY_WINDOW)

    workouts = (
        session.query(Workout)
        .filter(
            Workout.user_id == uid,
            Workout.workout_date >= lo,
            Workout.workout_date <= hi,
        )
        .all()
    )

    # Workouts already claimed by a done_auto / done_manual planned session are
    # off the table for new matches (one workout fulfils at most one session).
    by_wid = {w.id: w for w in workouts}
    claimed = {
        p.matched_workout_id
        for p in planned
        if p.matched_workout_id is not None
        and p.status in ("done_auto", "done_manual")
    }

    updated = 0
    post_apply: list[tuple] = []  # (user_id, workout_id, stats) after commit

    # Adjacent-day auto-match must not steal a workout from that day's own slot.
    # Mon strength + Tue strength + Tue lift used to tick Monday and leave Tuesday open.
    for p in planned:
        if p.status != "done_auto" or not p.matched_workout_id:
            continue
        w = by_wid.get(p.matched_workout_id)
        if w is None or w.workout_date is None or w.workout_date == p.planned_date:
            continue
        same_day_open = False
        for q in planned:
            if q is p or q.planned_date != w.workout_date:
                continue
            if _locked_status(q.status) and q.status != "done_auto":
                continue
            if q.status == "done_auto":
                continue
            if not _type_family_matches(q.session_type, w):
                continue
            same_day_open = True
            break
        if not same_day_open:
            continue
        claimed.discard(p.matched_workout_id)
        p.matched_workout_id = None
        p.status = "planned"
        p.updated_at = _now()
        _clear_plan_stamped_tss(w)
        updated += 1

    def _apply_decision(p, new_status, new_match) -> None:
        nonlocal updated
        if new_status is None:
            return
        target_status = new_status
        changed = False
        if new_status == "done_auto":
            if p.matched_workout_id != new_match or p.status != "done_auto":
                p.matched_workout_id = new_match
                p.status = "done_auto"
                claimed.add(new_match)
                changed = True
                try:
                    from backend.services.plan_match_apply import (
                        apply_planned_session_to_workout,
                    )
                    w = by_wid.get(new_match)
                    if w is not None:
                        _stats = apply_planned_session_to_workout(session, p, w)
                        post_apply.append((p.user_id, w.id, _stats))
                except Exception:
                    import logging as _logging
                    _logging.getLogger(__name__).warning(
                        "plan_match_apply failed for planned=%s workout=%s",
                        p.id, new_match, exc_info=True,
                    )
        else:
            if p.matched_workout_id is not None:
                p.matched_workout_id = None
                changed = True
            if p.status != target_status:
                p.status = target_status
                changed = True
        if changed:
            p.updated_at = _now()
            updated += 1

    def _open_slots():
        for p in planned:
            st = (p.session_type or "").lower()
            if st == "rest":
                continue
            if _locked_status(p.status):
                continue
            yield p

    # Pass 1: same-day auto-matches only, so Tuesday's lift lands on Tuesday.
    for p in _open_slots():
        same_day, off_day = _candidate_buckets(p, workouts, claimed)
        new_status, new_match = _decide_match(
            same_day, off_day, allow_off_day=False, planned_date=p.planned_date, today=today
        )
        _apply_decision(p, new_status, new_match)

    # Pass 2: leftover ±1-day matches, review, and missed (yesterday with no candidate).
    for p in _open_slots():
        same_day, off_day = _candidate_buckets(p, workouts, claimed)
        new_status, new_match = _decide_match(
            same_day, off_day, allow_off_day=True, planned_date=p.planned_date, today=today
        )
        if new_status is None:
            target = "planned"
            if p.matched_workout_id is not None or p.status != target:
                if p.matched_workout_id is not None:
                    p.matched_workout_id = None
                if p.status != target:
                    p.status = target
                p.updated_at = _now()
                updated += 1
            continue
        _apply_decision(p, new_status, new_match)

    session.commit()

    if post_apply:
        from backend.models import Workout as _Workout
        from backend.services.plan_match_apply import after_match_side_effects

        for uid, wid, stats in post_apply:
            w = session.get(_Workout, wid)
            if w is not None:
                after_match_side_effects(uid, w, stats=stats)

    counts: dict = {}
    for p in planned:
        counts[p.status] = counts.get(p.status, 0) + 1
    return {"updated": updated, "statuses": counts}


def unplanned_workout_ids(session: _Session, user_id, start: _date, end: _date) -> set:
    """Workout ids in [start,end] NOT linked to any planned session — ghosts.

    Every real, unmatched workout in the week surfaces (was: only when a
    same-day compatible-type planned session existed to map it to — which hid
    a logged run entirely on a day whose only planned session was strength,
    e.g. a Tuesday leg day masking that day's real run). The week bundle is
    always a single 7-day window, so this stays cheap regardless.
    """
    from backend.models import PlannedSession, Workout

    uid = user_id if isinstance(user_id, _uuid.UUID) else _uuid.UUID(str(user_id))

    matched_ids = {
        r[0] for r in session.query(PlannedSession.matched_workout_id)
        .filter(
            PlannedSession.user_id == uid,
            PlannedSession.planned_date >= start,
            PlannedSession.planned_date <= end,
            PlannedSession.matched_workout_id.isnot(None),
        )
        .all()
    }

    workouts = (
        session.query(Workout.id)
        .filter(
            Workout.user_id == uid,
            Workout.workout_date >= start,
            Workout.workout_date <= end,
        )
        .all()
    )
    return {w.id for w in workouts if w.id not in matched_ids}
