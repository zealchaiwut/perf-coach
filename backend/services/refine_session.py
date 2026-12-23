"""AI refinement of ONE planned session, draft or kept (#2315).

Same pipeline as ``refine_week_draft`` scoped to a session: context, layer-2 options for that
slot (``draft_options``), one ``llm.complete_structured`` call, validation through
``refinement_validation.validate_edit``, accept through ``refinement_validation._write``.
No new rules and no numbers here. The call counts toward the weekly limit (a ``draft_proposals``
row with status ``session_ready``); the whole-week review never sees it. A kept session stays kept:
only its content (or, if the user ticked it, its day) changes.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.models import DraftProposal, DraftProposalItem, PlannedSession, RevampLoadSettings
from backend.services import ai_refinement_metrics as metrics, draft_options, llm, refine_week_draft as rw
from backend.services import refinement_validation as rv
from backend.services.v3_load_plan import monday, settings_from_row
from backend.utils.log import get_logger

_log = get_logger(__name__)

READY, APPLIED, KEPT = "session_ready", "session_applied", "session_kept"
EDIT_KINDS = ("pick", "exercise_swap", "day_swap")

# reason -> (message, link). Order is the order they are checked.
_REASONS = {
    "server_off": ("Off on this server. Set LLM_COACH_ENABLED and the API key.", "/settings", "red", "Settings"),
    "kill_switch": ("Switched off by the admin.", "/admin/ai-refinement", "red", None),
    "user_off": ("Off in your plan settings.", "/v2/performance?tab=season&settings=1", "amber", "Turn on"),
    "limit": ("No refinements left this week. Resets on Monday.", "/v2/performance?tab=season&settings=1", "amber", None),
}


class SessionNotRefinable(Exception):
    pass


def reason_for(settings: dict, *, llm_on: bool, global_on: bool, used: int) -> Optional[str]:
    if not llm_on:
        return "server_off"
    if not global_on:
        return "kill_switch"
    if not settings.get("ai_refine_enabled"):
        return "user_off"
    if used >= rw.MAX_PER_WEEK:
        return "limit"
    return None


def availability_dict(reason: Optional[str], used: int) -> dict:
    msg, href, tone, link_label = _REASONS.get(reason, (None, None, None, None))
    return {"available": reason is None, "reason": reason, "message": msg, "href": href,
            "tone": tone, "link_label": link_label,
            "used": used, "max": rw.MAX_PER_WEEK}


def _used(db: Session, user_id, ws: date) -> int:
    return int(db.query(func.count(DraftProposal.id)).filter(
        DraftProposal.user_id == user_id, DraftProposal.week_start == ws).scalar() or 0)


def availability(db: Session, user_id, week_start: date) -> dict:
    ws = monday(week_start)
    settings = settings_from_row(db.get(RevampLoadSettings, user_id))
    used = _used(db, user_id, ws)
    return availability_dict(reason_for(settings, llm_on=llm.llm_enabled(),
                                        global_on=metrics.refinement_globally_enabled(), used=used), used)


def _as_editable(row: dict, target_id: str) -> dict:
    """The target counts as an open draft for validation, kept or not. Every other row is as stored."""
    if str(row["id"]) != str(target_id):
        return row
    return {**row, "plan_source": "draft", "status": "draft"}


def scoped_edits(out: object, rows: list[dict], target_id: str, state: dict, *, allow_move: bool) -> list[tuple]:
    """(edit, error) for each model edit; edits not about the target are dropped as errors."""
    target = next(r for r in rows if str(r["id"]) == str(target_id))
    tdate = draft_options._d(target["planned_date"])
    res: list[tuple] = []
    for e in (out.get("edits") if isinstance(out, dict) else None) or []:
        if not isinstance(e, dict):
            continue
        k = e.get("kind")
        if k not in EDIT_KINDS:
            err = "only pick, exercise_swap and day_swap apply to one session"
        elif k == "pick" and str(e.get("slot_ref")) != str(target_id):
            err = "edit is not about this session"
        elif k == "exercise_swap" and str(e.get("session_ref")) != str(target_id):
            err = "edit is not about this session"
        elif k == "day_swap" and not allow_move:
            err = "moving the session was not allowed"
        elif k == "day_swap" and tdate not in (draft_options._d(e.get("a")), draft_options._d(e.get("b"))):
            err = "edit is not about this session"
        else:
            err = rv.validate_edit(e, {**state, "rows": [_as_editable(r, target_id) for r in rows]})
        res.append((e, err))
    return res


def _scoped_opts(rows: list[dict], target_id: str, state: dict, allow_move: bool) -> dict:
    erows = [_as_editable(r, target_id) for r in rows]
    opts = draft_options.build_options(erows, hard_hours=state.get("hard_hours", 48),
                                       blocked=state.get("blocked"), equipment=state.get("equipment"))
    tdate = draft_options._d(next(r for r in rows if str(r["id"]) == str(target_id))["planned_date"])
    t = str(target_id)
    return {"slots": {k: v for k, v in opts["slots"].items() if k == t},
            "swaps": {k: v for k, v in opts["swaps"].items() if k == t},
            "day_moves": [m for m in opts["day_moves"]
                          if allow_move and tdate in (draft_options._d(m["a"]), draft_options._d(m["b"]))]}


def _target_hash(r: dict) -> str:
    return rw._sha([str(r["id"]), str(r["planned_date"]), r["session_v2"]])


def refine_session(db: Session, user_id, session_id: str, *, allow_move: bool = False,
                   call: Optional[Callable] = None) -> dict:
    """Run one scoped refinement and save it as a ``session_ready`` proposal. Never raises on LLM failure.

    Raises LookupError (404), SessionNotRefinable (409), rw.RefineDisabled (409), rw.RefineLimit (429).
    """
    try:
        ps = db.get(PlannedSession, uuid.UUID(str(session_id)))
    except ValueError:
        raise LookupError("session not found")
    if ps is None or str(ps.user_id) != str(user_id):
        raise LookupError("session not found")
    if ps.matched_workout_id is not None or (ps.status or "draft") in (*metrics.TERMINAL, "partial"):
        raise SessionNotRefinable("a finished session cannot be refined")
    ws = monday(ps.planned_date)
    settings = settings_from_row(db.get(RevampLoadSettings, user_id))
    used = _used(db, user_id, ws)
    reason = reason_for(settings, llm_on=llm.llm_enabled(), global_on=metrics.refinement_globally_enabled(), used=used)
    if reason == "limit":
        raise rw.RefineLimit(used)
    if reason:
        raise rw.RefineDisabled(_REASONS[reason][0])
    week_rows = rv._week_rows(db, user_id, ws)
    rows = [rv._dict(r) for r in week_rows]
    tid = str(ps.id)
    state = rv._state_for(db, user_id, ws, rows)
    target_row = next(r for r in rows if r["id"] == tid)
    ctx = rw.build_context(db, user_id, ws, settings, [target_row])
    opts = _scoped_opts(rows, tid, state, allow_move)
    prop = DraftProposal(user_id=user_id, week_start=ws, base_hash=_target_hash(target_row),
                         input_hash=rw._sha({"ctx": ctx, "opts": opts, "session": tid})[:64], status="pending")
    db.add(prop)
    db.flush()
    usage: dict = {}
    fut = rw._pool.submit(call or rw._call, ctx, opts, usage)
    try:
        out = fut.result(timeout=rw.TIMEOUT_S)
        err = None if isinstance(out, dict) and isinstance(out.get("edits"), list) else "bad JSON from model"
    except Exception as exc:  # the LLM path never raises into the request
        out, err = None, f"llm error: {exc}"[:200]
    prop.finished_at = datetime.now(timezone.utc)
    if usage:
        prop.model, prop.tokens_in, prop.tokens_out = usage.get("model"), usage.get("tokens_in"), usage.get("tokens_out")
    if err:
        prop.status, prop.error = "failed", err
        db.commit()
        return {"state": "failed", "proposal_id": str(prop.id), "message": "AI refinement did not finish. Your session is unchanged.",
                "changes": [], "used": used + 1, "max": rw.MAX_PER_WEEK}
    changes = []
    for e, e_err in scoped_edits(out, rows, tid, state, allow_move=allow_move):
        it = rw._item(e, e_err, opts, str(uuid.uuid4())[:8] if e.get("kind") == "day_swap" else None)
        it.proposal_id = prop.id
        db.add(it)
        db.flush()
        if e_err is None:
            changes.append(describe(it))
    prop.status = READY if changes else "session_none"
    db.commit()
    return {"state": "ready" if changes else "none", "proposal_id": str(prop.id), "changes": changes,
            "message": None if changes else "AI found nothing to change in this session.",
            "used": used + 1, "max": rw.MAX_PER_WEEK}


def describe(it: DraftProposalItem) -> dict:
    """The compare layout (board 20c): Python vs AI, the reason."""
    b, a = it.before or {}, it.after or {}
    if it.kind == "pick":
        line, py, ai = "Variant", str(b.get("option_id") or "current").split(":")[-1], str(a.get("option_id") or "").split(":")[-1]
    elif it.kind == "day_swap":
        line, py, ai = "Move", f"{b.get('a')} / {b.get('b')}", f"{a.get('a')} / {a.get('b')}"
    else:
        line, py, ai = "Exercise", str(b.get("exercise") or ""), str(a.get("exercise") or "")
    return {"id": str(it.id), "kind": it.kind, "kind_line": line, "python": py, "ai": ai, "reason": it.reason}


def _load_ready(db: Session, user_id, proposal_id) -> tuple:
    prop = db.get(DraftProposal, proposal_id)
    if prop is None or str(prop.user_id) != str(user_id) or not (prop.status or "").startswith("session_"):
        raise LookupError("proposal not found")
    return prop, db.query(DraftProposalItem).filter(DraftProposalItem.proposal_id == prop.id).all()


def keep_proposal(db: Session, user_id, proposal_id) -> dict:
    prop, items = _load_ready(db, user_id, proposal_id)
    if prop.status == READY:
        prop.status = KEPT
        now = datetime.now(timezone.utc)
        for it in items:
            if it.decision == "pending":
                it.decision, it.decided_at = "kept_python", now
        db.commit()
    return {"status": prop.status}


def accept_proposal(db: Session, user_id, proposal_id, *, invalidate: Optional[Callable] = None) -> dict:
    """Write the valid items through the planned-session update shape, after re-validating on the live week."""
    prop, items = _load_ready(db, user_id, proposal_id)
    if prop.status != READY:
        raise rv.ProposalStale("this proposal was already decided")
    live = [i for i in items if i.valid and i.decision == "pending" and i.kind in EDIT_KINDS]
    tid = next((str(r) for i in live for r in (i.session_refs or []) if r), None)
    week_rows = rv._week_rows(db, user_id, prop.week_start)
    rows = [rv._dict(r) for r in week_rows]
    orm = {str(r.id): r for r in week_rows}
    target = next((r for r in rows if r["id"] == tid), None)
    if tid is None:  # a day swap names dates, not ids: the target is the session the proposal was hashed on
        target = next((r for r in rows if _target_hash(r) == prop.base_hash), None)
        tid = target["id"] if target else None
    if target is None or _target_hash(target) != prop.base_hash:
        prop.status = "stale"
        db.commit()
        raise rv.ProposalStale("the session changed since this proposal was made")
    state = rv._state_for(db, user_id, prop.week_start, rows)
    cur = [_as_editable(r, tid) for r in rows]
    applied, rejected = [], []
    groups: dict[str, list] = {}
    for i in live:
        groups.setdefault(i.group_id or str(i.id), []).append(i)
    try:
        for members in groups.values():
            edits, bad = [], None
            for it in members:
                e = rv._edit_of(it)
                bad = rv.validate_edit(e, {**state, "rows": cur})
                if bad:
                    break
                edits.append(e)
                cur = rv.apply_to_rows(e, cur)
            if bad:
                rejected += [{"item_id": str(i.id), "reason": bad} for i in members]
                continue
            for e in edits:
                rv._write(e, orm)
            applied += members
        now = datetime.now(timezone.utc)
        for it in applied:
            it.decision, it.decided_at = "accepted", now
        if applied:
            prop.status = APPLIED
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
