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
    return __import__("backend.services.source_registry", fromlist=["x"]).is_synced_source(getattr(workout, "source", None))


def _clear_plan_stamped_tss(workout) -> None:
    """Drop TSS the matcher stamped onto an empty Strava/Stryd strength row."""
    if workout is None or not _is_synced_source(workout):
        return
    if (getattr(workout, "tss_source", None) or "") != "manual":
        return
    workout.tss = None
    workout.tss_source = None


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
        .filter(PlannedSession.status != "draft", PlannedSession.user_id == uid, PlannedSession.matched_workout_id.isnot(None))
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


# ── Matching helpers (#2050) ──────────────────────────────────────────────────
_RUN_TYPE_ALIASES = {
    "intervals": "interval", "interval": "interval", "long": "longrun",
    "long_run": "longrun", "long-run": "longrun", "longrun": "longrun",
    "easy": "easy", "recovery": "easy", "tempo": "tempo", "threshold": "tempo",
    "race": "race",
}
_NAME_HINTS = (
    ("interval", "interval"), ("long run", "longrun"), ("long", "longrun"),
    ("tempo", "tempo"), ("race", "race"), ("easy", "easy"),
)


_QUALITY = {"interval", "tempo", "race"}


def _canon_run_type(value) -> str | None:
    if not value:
        return None
    return _RUN_TYPE_ALIASES.get(str(value).strip().lower())


def planned_run_type(planned) -> str | None:
    """Run type of a planned run: structure.run_subtype, else name keywords."""
    st = planned.structure if isinstance(planned.structure, dict) else {}
    rt = _canon_run_type(st.get("run_subtype"))
    if rt:
        return rt
    name = (getattr(planned, "name", None) or "").lower()
    for kw, rt in _NAME_HINTS:
        if name.startswith(kw):
            return rt
    return None


def workout_run_type(workout) -> str | None:
    return _canon_run_type(getattr(workout, "run_subtype", None))


def _name_run_type(workout) -> str | None:
    name = (getattr(workout, "name", None) or "").lower()
    for kw, rt in _NAME_HINTS:
        if kw in name:
            return rt
    return None


def long_vs_quality(planned, workout) -> bool:
    """#2133: a tempo/interval run never satisfies a long run, nor a long run a quality plan."""
    if _plan_kind(planned.session_type) != "run":
        return False
    prt = planned_run_type(planned)
    wrt = workout_run_type(workout) or _name_run_type(workout)
    return (prt == "longrun" and wrt in _QUALITY) or (wrt == "longrun" and prt in _QUALITY)


def _plan_kind(session_type: str) -> str | None:
    st = (session_type or "").lower()
    if st == "run":
        return "run"
    if st in ("strength", "plyo"):
        return "gym"
    return None


def _workout_kind(workout) -> str:
    wt = (workout.workout_type or "").lower()
    if wt == "run":
        return "run"
    if wt in ("mobility", "yoga", "stretch", "stretching"):
        return "mobility"
    return "gym"


def _planned_secs(planned) -> int | None:
    secs = _planned_duration_seconds(planned.structure)
    if secs:
        return secs
    st = planned.structure if isinstance(planned.structure, dict) else {}
    try:
        mins = float(st.get("duration_minutes"))
    except (TypeError, ValueError):
        return None
    return int(round(mins * 60)) if mins > 0 else None


def _score(planned, workout, ratio) -> float:
    """Higher is better: run-type agreement (0..2) + duration closeness (0..1)."""
    s = 0.0
    if _plan_kind(planned.session_type) == "run":
        prt, wrt = planned_run_type(planned), workout_run_type(workout)
        if prt and wrt:
            s += 2.0 if prt == wrt else 0.0
        else:
            s += 1.0
    elif (planned.session_type or "").lower() == (workout.workout_type or "").lower():
        s += 1.0
    s += 1.0 - min(ratio, 1.0) if ratio is not None else 0.5
    return s


def _types_compatible(planned, workout) -> bool:
    """True when run types agree, or neither side has one (non-runs always agree).

    #2123: an unknown type no longer passes — an unreviewed run never matches
    on a type it was never given. Same-day unknowns still pair in tier 2.
    """
    if _plan_kind(planned.session_type) != "run":
        return True
    prt, wrt = planned_run_type(planned), workout_run_type(workout)
    if prt is None and wrt is None:
        return True  # nothing typed on either side: duration/day decide
    return prt == wrt


def reconcile_user(session: _Session, user_id, *, since: _date | None = None) -> dict:
    """Run the matcher for one user against their reconciled workouts.

    Tiered, globally-scored assignment (see docs/calculations/plan-matching.md):

    1. same day, same kind (run/strength), run type agreeing;
    2. same day, any run type — a run type mismatch is flagged ``match_swapped``;
    3. +-1 day, same kind, run type agreeing, duration within 40%, only for
       plans still open after tiers 1-2.

    Never matches across more than 1 day, nor a run to a strength plan. Inside a
    tier the best (run type, duration closeness) score wins. A plan left without
    a match once its day has ended is ``missed_auto`` (rest is never missed).
    ``done_manual`` / ``missed_manual`` / ``skipped`` are never touched; every
    other plan is re-evaluated, so wrong ``done_auto`` links self-heal.
    ``since`` limits the sweep to plans on/after that date.

    Returns ``{"updated": n, "statuses": {status: count}, "changes": [...]}``.
    """
    from backend.models import PlannedSession, Workout

    uid = user_id if isinstance(user_id, _uuid.UUID) else _uuid.UUID(str(user_id))
    today = today_bangkok()

    all_planned = (
        session.query(PlannedSession)
        .filter(PlannedSession.status != "draft", PlannedSession.user_id == uid)
        .filter(PlannedSession.session_type != "mobility")
        .filter(PlannedSession.status != "skipped")
        .all()
    )
    empty = {"updated": 0, "statuses": {}, "changes": []}
    if since is not None:
        all_planned = [p for p in all_planned if p.planned_date is not None and p.planned_date >= since]
    if not all_planned:
        return empty
    dates = [p.planned_date for p in all_planned if p.planned_date is not None]
    if not dates:
        return empty
    lo = min(dates) - _timedelta(days=DAY_WINDOW)
    hi = max(dates) + _timedelta(days=DAY_WINDOW)

    workouts = (
        session.query(Workout)
        .filter(Workout.user_id == uid, Workout.workout_date >= lo, Workout.workout_date <= hi)
        .all()
    )

    # Manually resolved sessions are locked; their workouts are off the table.
    locked_states = ("done_manual", "missed_manual", "missed")
    claimed = {
        p.matched_workout_id for p in all_planned
        if p.status == "done_manual" and p.matched_workout_id is not None
    }
    open_plans = [
        p for p in all_planned
        if (p.session_type or "").lower() != "rest"
        and p.status not in locked_states
        and p.planned_date is not None
        and _plan_kind(p.session_type) is not None
    ]
    by_wid = {w.id: w for w in workouts}
    workouts = [w for w in workouts if w.workout_date is not None and w.id not in claimed]

    assigned: dict = {}  # plan.id -> (workout, swapped)
    used: set = set()

    def _run_tier(tier: int):
        pairs = []
        for p in open_plans:
            if p.id in assigned:
                continue
            kind = _plan_kind(p.session_type)
            psecs = _planned_secs(p)
            for w in workouts:
                if w.id in used or _workout_kind(w) != kind:
                    continue
                if str(w.id) in (getattr(p, "excluded_workout_ids", None) or []):
                    continue  # #2108: the user said "not this plan"
                delta = abs((w.workout_date - p.planned_date).days)
                ratio = _duration_ratio(psecs, w)
                if kind == "run":
                    # #2098: under 30% of the plan => unplanned, the plan stays open.
                    from backend.services.plan_vs_done import PARTIAL_MIN, share_of_plan
                    sh = share_of_plan(p, w)
                    if sh is not None and sh < PARTIAL_MIN:
                        continue
                if long_vs_quality(p, w):
                    continue  # #2133: unplanned unless the user links them by hand
                if tier == 1:
                    if delta != 0 or not _types_compatible(p, w):
                        continue
                elif tier == 2:
                    if delta != 0 or kind != "run":
                        continue
                    # An easy run never stands in for a quality session
                    # (interval / tempo / race): that plan was missed.
                    if workout_run_type(w) == "easy" and planned_run_type(p) in _QUALITY:
                        continue
                else:
                    if delta != 1 or not _types_compatible(p, w):
                        continue
                    if ratio is not None and ratio > DURATION_REVIEW:
                        continue
                pairs.append((-_score(p, w, ratio), p.planned_date, str(p.id), str(w.id), p, w))
        pairs.sort(key=lambda t: t[:4])
        for _, _, _, _, p, w in pairs:
            if p.id in assigned or w.id in used:
                continue
            swapped = (
                tier == 2
                and planned_run_type(p) is not None
                and workout_run_type(w) is not None
                and planned_run_type(p) != workout_run_type(w)
            )
            assigned[p.id] = (w, swapped)
            used.add(w.id)

    for tier in (1, 2, 3):
        _run_tier(tier)

    updated = 0
    changes: list[dict] = []
    post_apply: list[tuple] = []
    for p in open_plans:
        old = (p.status, p.matched_workout_id, bool(getattr(p, "match_swapped", False)))
        if p.id in assigned:
            w, swapped = assigned[p.id]
            new = ("done_auto", w.id, swapped)
        elif today > p.planned_date:
            new = ("missed_auto", None, False)
        else:
            new = ("planned", None, False)
        if new == old:
            continue
        # A wrong done_auto link being undone: drop TSS it stamped on a synced row.
        if old[0] == "done_auto" and old[1] is not None and old[1] != new[1]:
            _clear_plan_stamped_tss(by_wid.get(old[1]))
        p.status, p.matched_workout_id = new[0], new[1]
        p.match_swapped = new[2]
        p.updated_at = _now()
        updated += 1
        changes.append({
            "planned_id": str(p.id), "planned_date": str(p.planned_date),
            "planned_name": getattr(p, "name", None),
            "from": old[0], "to": new[0],
            "from_workout_id": str(old[1]) if old[1] else None,
            "workout_id": str(new[1]) if new[1] else None,
            "swapped": new[2],
        })
        if new[0] == "done_auto" and old[1] != new[1]:
            try:
                from backend.services.plan_match_apply import apply_planned_session_to_workout
                w = assigned[p.id][0]
                post_apply.append((p.user_id, w.id, apply_planned_session_to_workout(session, p, w)))
            except Exception:
                import logging as _logging
                _logging.getLogger(__name__).warning(
                    "plan_match_apply failed for planned=%s", p.id, exc_info=True,
                )

    # Needs-review is retired: nothing is left ambiguous.
    for p in all_planned:
        if p.status == "needs_review":
            p.status = "missed_auto" if p.planned_date < today else "planned"
            p.matched_workout_id = None
            p.updated_at = _now()
            updated += 1

    session.commit()

    if post_apply:
        from backend.models import Workout as _Workout
        from backend.services.plan_match_apply import after_match_side_effects

        for puid, wid, stats in post_apply:
            w = session.get(_Workout, wid)
            if w is not None:
                after_match_side_effects(puid, w, stats=stats)

    counts: dict = {}
    for p in all_planned:
        counts[p.status] = counts.get(p.status, 0) + 1
    return {"updated": updated, "statuses": counts, "changes": changes}


def rematch_recent(session: _Session, weeks: int = 8, user_ids=None) -> dict:
    """Re-run the matcher for the last ``weeks`` weeks for every user and log changes."""
    import logging as _logging
    from backend.models import PlannedSession

    log = _logging.getLogger(__name__)
    since = today_bangkok() - _timedelta(weeks=weeks)
    if user_ids is None:
        user_ids = [r[0] for r in session.query(PlannedSession.user_id).distinct().all()]
    out = {}
    for uid in user_ids:
        res = reconcile_user(session, uid, since=since)
        out[str(uid)] = res["changes"]
        for c in res["changes"]:
            log.info("rematch user=%s %s %s: %s -> %s (workout %s -> %s, swapped=%s)",
                     uid, c["planned_date"], c["planned_name"], c["from"], c["to"],
                     c["from_workout_id"], c["workout_id"], c["swapped"])
    return out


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
