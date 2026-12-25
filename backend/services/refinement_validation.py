"""Validation and accept path for AI refinement edits (#2286 U-2).

No new rules: every check comes from an existing owner.
  * per-edit rules: ``draft_options.validate_edit`` (fixed lists, offered options, swap lists,
    hard-day gap and quality-before-long via ``slot_catalog.is_hard_day``);
  * blocked / recovery days: the ``blocked`` set the caller builds from the season owners;
  * whole week: the TSS band (``week_draft._BAND``), ``hours_available`` and the intensity
    guardrail (``intensity_mix.over_target``), on the week as it would be after the edits.

``week_state`` is a plain dict (see ``build_week_state``): week_start, rows, hard_hours, blocked,
equipment, target_tss, hours_available, intensity_target, pace.
Accepting re-validates against the week as it is now; a changed ``base_hash`` makes the whole
proposal stale. A linked group (a day swap) applies together or not at all, in one commit.
"""
from __future__ import annotations

import copy
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Optional

from backend.models import DraftProposal, DraftProposalItem, PlannedSession
from backend.services import draft_options, intensity_mix, slot_catalog as sc, week_slots
from backend.services.week_draft import _BAND

_D = draft_options._d


def _slot(row: dict) -> Optional[str]:
    return draft_options._slot_of(row)


def build_week_state(week_start: date, rows: list[dict], settings: dict, *, target_tss: Optional[float] = None,
                     blocked: Optional[set] = None, intensity_target: Optional[dict] = None,
                     pace: Optional[float] = None) -> dict[str, Any]:
    """Assemble the state from rows (id, planned_date, session_v2, status, plan_source) and settings."""
    return {"week_start": week_start, "rows": rows,
            "hard_hours": int(settings.get("hard_days_apart_hours") or 48),
            "blocked": set(blocked or ()), "equipment": settings.get("equipment"),
            "target_tss": target_tss, "hours_available": settings.get("hours_available"),
            "intensity_target": intensity_target, "pace": pace}


def _editable(row: dict) -> bool:
    """Kept, coach and done sessions are never changed: only open drafts."""
    return (row.get("plan_source") or "draft") == "draft" and row.get("status") in (None, "draft")


def _refs(edit: dict) -> list[str]:
    k = edit.get("kind")
    return {"pick": [edit.get("slot_ref")], "exercise_swap": [edit.get("session_ref")]}.get(k, [])


def apply_to_rows(edit: dict, rows: list[dict]) -> list[dict]:
    """The week after one edit (copies; the input is untouched). Pure data, no numbers invented."""
    out = copy.deepcopy(rows)
    by_id = {str(r["id"]): r for r in out}
    k = edit.get("kind")
    if k == "pick":
        r = by_id.get(str(edit.get("slot_ref")))
        if r is not None:
            slot, _, variant = str(edit.get("option_id")).partition(":")
            v2 = dict(r.get("session_v2") or {})
            v2["slot"], v2["variant"] = slot, variant
            r["session_v2"] = v2
            eff = (r.get("option_effects") or {}).get(edit.get("option_id")) or {}
            r.update({k2: eff[k2] for k2 in ("minutes", "tss", "run_subtype", "intensity_mix") if k2 in eff})
    elif k == "day_swap":
        a, b = _D(edit.get("a")), _D(edit.get("b"))
        for r in out:
            d = _D(r["planned_date"])
            if d == a:
                r["planned_date"] = b
            elif d == b:
                r["planned_date"] = a
    elif k == "exercise_swap":
        r = by_id.get(str(edit.get("session_ref")))
        if r is not None:
            for sec in (r.get("session_v2") or {}).get("sections") or []:
                for ex in sec.get("exercises") or []:
                    if isinstance(ex, dict) and ex.get("name") == edit.get("from"):
                        ex["name"] = edit.get("to")
    return out


def _row_tss(r: dict, pace: Optional[float]) -> float:
    if r.get("tss") is not None:
        return float(r["tss"])
    if r.get("minutes") and r.get("session_type", "run") == "run":
        return float(week_slots.run_tss(float(r["minutes"]), r.get("run_subtype") or "easy",
                                        r.get("intensity_mix"), pace))
    return 0.0


def check_week(rows: list[dict], state: dict) -> Optional[str]:
    """Whole-week guards on ``rows``: TSS band, hours available, intensity guardrail."""
    tgt = state.get("target_tss")
    if tgt:
        tss = sum(_row_tss(r, state.get("pace")) for r in rows)
        if not (tgt * (1 - _BAND) <= tss <= tgt * (1 + _BAND)):
            return f"week TSS {tss:.0f} would leave the {tgt * (1 - _BAND):.0f}-{tgt * (1 + _BAND):.0f} band"
    hrs = state.get("hours_available")
    if hrs:
        mins = sum(float(r.get("minutes") or 0) for r in rows if _slot(r) != "race")
        if mins > float(hrs) * 60.0:
            from backend.utils.duration import format_duration, format_hours
            return f"week would run {format_duration(mins)}, over the {format_hours(hrs)} available"
    target = state.get("intensity_target")
    if target:
        runs = [(float(r["minutes"]), r.get("run_subtype"), r.get("intensity_mix"))
                for r in rows if r.get("minutes") and r.get("session_type", "run") == "run" and _slot(r) != "race"]
        if intensity_mix.over_target(intensity_mix.zone_minutes(runs), target):
            return "week would break the intensity guardrail"
    return None


def _plyo_before_quality(rows: list[dict]) -> bool:
    plyo = [_D(r["planned_date"]) for r in rows if _slot(r) == "plyo"]
    quality = {_D(r["planned_date"]) for r in rows if draft_options._hard(r) and _slot(r) != "long"}
    return any(p + timedelta(days=1) in quality for p in plyo)


def validate_edit(edit: dict, week_state: dict) -> Optional[str]:
    """None when valid, else the reason. Reuses the layer 1/2 owners; adds no rules."""
    rows, ws = week_state["rows"], week_state["week_start"]
    by_id = {str(r["id"]): r for r in rows}
    opts = draft_options.build_options(rows, hard_hours=week_state.get("hard_hours", 48),
                                       blocked=week_state.get("blocked"), equipment=week_state.get("equipment"))
    err = draft_options.validate_edit(edit, opts, ws)
    if err:
        return err
    k = edit.get("kind")
    for ref in _refs(edit):
        if not _editable(by_id[str(ref)]):
            return "session is kept, coach or done and cannot change"
    if k == "day_swap":
        a, b = _D(edit["a"]), _D(edit["b"])
        blocked = {_D(x) for x in week_state.get("blocked") or ()}
        if a in blocked or b in blocked:
            return "swap touches a blocked or recovery day"
        moved = [r for r in rows if _D(r["planned_date"]) in (a, b)]
        if not moved or any(not _editable(r) for r in moved):
            return "swap touches a kept, coach or done session"
    if k in ("pick", "day_swap", "exercise_swap"):
        after = apply_to_rows(edit, rows)
        if k == "day_swap" and _plyo_before_quality(after) and not _plyo_before_quality(rows):
            return "plyo would land the day before quality"
        if k != "exercise_swap":
            return check_week(after, week_state)
    return None


# ---- accept path ---------------------------------------------------------------------------

class ProposalStale(Exception):
    pass


def _week_rows(db, user_id, ws: date) -> list:
    return db.query(PlannedSession).filter(
        PlannedSession.user_id == user_id, PlannedSession.planned_date >= ws,
        PlannedSession.planned_date <= ws + timedelta(days=6)).all()


def _items(db, proposal_id) -> list:
    return db.query(DraftProposalItem).filter(DraftProposalItem.proposal_id == proposal_id).all()


def _state_for(db, user_id, ws: date, row_dicts: list[dict]) -> dict:
    from backend.models import RevampLoadSettings
    from backend.services.v3_load_plan import settings_from_row, week_from_applied
    settings = settings_from_row(db.get(RevampLoadSettings, user_id))
    target = (week_from_applied(db, user_id, ws) or {}).get("target_tss")
    blocked: set = set()
    for rng in settings.get("blocked_ranges") or []:
        a, b = _D(rng.get("start") or rng.get("from")), _D(rng.get("end") or rng.get("to"))
        if a and b:
            blocked |= {a + timedelta(days=i) for i in range((b - a).days + 1)}
    return build_week_state(ws, row_dicts, settings, target_tss=target, blocked=blocked)


def _dict(r) -> dict:
    return {"id": str(r.id), "planned_date": r.planned_date, "session_type": r.session_type, "name": r.name,
            "session_v2": r.session_v2, "status": r.status, "plan_source": r.plan_source}


def _edit_of(it) -> dict:
    k, a, b = it.kind, it.after or {}, it.before or {}
    reason = it.reason or "accepted"
    if k == "pick":
        return {"kind": k, "slot_ref": (it.session_refs or [None])[0], "option_id": a.get("option_id"), "reason": reason}
    if k == "day_swap":
        return {"kind": k, "a": b.get("a"), "b": b.get("b"), "reason": reason}
    if k == "exercise_swap":
        return {"kind": k, "session_ref": (it.session_refs or [None])[0], "from": b.get("exercise"),
                "to": a.get("exercise"), "reason": reason}
    return {"kind": k, "reason": reason}


def _write(edit: dict, orm: dict) -> None:
    """Write through the planned-session update shape: session_v2 mirrored to structure."""
    k = edit["kind"]
    now = datetime.now(timezone.utc)
    if k == "day_swap":
        a, b = _D(edit["a"]), _D(edit["b"])
        for r in orm.values():
            if r.planned_date == a:
                r.planned_date = b
            elif r.planned_date == b:
                r.planned_date = a
            else:
                continue
            r.updated_at = now
        return
    r = orm[str(edit.get("slot_ref") or edit.get("session_ref"))]
    v2 = copy.deepcopy(r.session_v2 or {})
    if k == "pick":
        v2["slot"], _, v2["variant"] = str(edit["option_id"]).partition(":")
    else:
        for sec in v2.get("sections") or []:
            for ex in sec.get("exercises") or []:
                if isinstance(ex, dict) and ex.get("name") == edit["from"]:
                    ex["name"] = edit["to"]
    r.session_v2, r.structure, r.updated_at = v2, v2, now


def accept_proposal(db, user_id, proposal_id, item_ids: Optional[list] = None, *,
                    rows_fn: Callable = _week_rows, items_fn: Callable = _items,
                    state_fn: Callable = _state_for, hash_fn: Optional[Callable] = None,
                    invalidate: Optional[Callable] = None) -> dict:
    """Accept chosen items (default: all valid pending ones). Raises ProposalStale; atomic.

    Each group is re-validated against the live week; a group with any invalid member is
    skipped whole. Valid groups are written in one transaction (a single commit).
    """
    from backend.services.refine_week_draft import base_hash
    prop = db.get(DraftProposal, proposal_id)
    if prop is None or str(prop.user_id) != str(user_id):
        raise LookupError("proposal not found")
    orm_rows = rows_fn(db, user_id, prop.week_start)
    drafts = [r for r in orm_rows if (r.plan_source or "") == "draft"]
    if (hash_fn or base_hash)([_dict(r) for r in drafts]) != prop.base_hash:
        prop.status = "stale"
        db.commit()
        raise ProposalStale("the week changed since this proposal was made")
    items = [i for i in items_fn(db, prop.id) if i.valid and i.decision == "pending"
             and i.kind in ("pick", "day_swap", "exercise_swap")]
    if item_ids is not None:
        want = {str(x) for x in item_ids}
        items = [i for i in items if str(i.id) in want]
    groups: dict[str, list] = {}
    for i in items:
        groups.setdefault(i.group_id or str(i.id), []).append(i)
    orm = {str(r.id): r for r in orm_rows}
    cur = [_dict(r) for r in drafts]
    applied, rejected = [], []
    try:
        for members in groups.values():
            # Validate sequentially on a scratch copy so a group sees its own earlier moves.
            scratch, edits, bad = cur, [], None
            for it in members:
                e = _edit_of(it)
                bad = validate_edit(e, state_fn(db, user_id, prop.week_start, scratch))
                if bad:
                    break
                edits.append(e)
                scratch = apply_to_rows(e, scratch)
            if bad:
                rejected += [{"item_id": str(i.id), "reason": bad} for i in members]
                continue
            for e in edits:
                _write(e, orm)
            cur = scratch
            applied += members
        now = datetime.now(timezone.utc)
        for it in applied:
            it.decision, it.decided_at = "accepted", now
        prop.status = ("applied" if applied and not rejected and len(applied) == len(items) else
                       "partly_applied" if applied else prop.status)
        db.commit()
    except Exception:
        db.rollback()
        raise
    if applied:
        if invalidate is None:
            from backend.services import home_cache
            invalidate = home_cache.invalidate
        invalidate(user_id)
    return {"status": prop.status, "applied": [str(i.id) for i in applied], "rejected": rejected}
