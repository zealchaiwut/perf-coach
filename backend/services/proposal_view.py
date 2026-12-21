"""Read side of an AI refinement proposal for the Week board, Home and compare drawer (#2287 U-3).

No new rules or numbers: the board state comes from the proposal row, the staleness check is
``refine_week_draft.base_hash``, and the per-change result line is the existing week check
(``refinement_validation.apply_to_rows`` / ``check_week`` / ``_row_tss``) run on a copy of the week.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.models import DraftProposal, DraftProposalItem, PlannedSession, RevampLoadSettings
from backend.services import refine_week_draft as rw, refinement_validation as rv
from backend.services.v3_load_plan import monday, settings_from_row

_LIVE = ("pending", "ready", "stale", "failed", "partly_applied")


def _label(row: Optional[dict]) -> str:
    if not row:
        return "Session"
    v2 = row.get("session_v2") or {}
    return str(row.get("name") or v2.get("slot") or "Session")


def _describe(it: DraftProposalItem, by_id: dict) -> dict:
    refs = [str(r) for r in (it.session_refs or []) if r]
    rows = [by_id.get(r) for r in refs]
    b, a = it.before or {}, it.after or {}
    if it.kind == "pick":
        title = _label(rows[0] if rows else None)
        line, py, ai = "Variant", str(b.get("option_id") or "current").split(":")[-1], str(a.get("option_id") or "").split(":")[-1]
    elif it.kind == "day_swap":
        title, line = "Day swap", "Move"
        py = f"{b.get('a')} / {b.get('b')}"
        ai = f"{a.get('a')} / {a.get('b')}"
    else:
        title = _label(rows[0] if rows else None)
        line, py, ai = "Exercise", str(b.get("exercise") or ""), str(a.get("exercise") or "")
    return {"id": str(it.id), "group_id": it.group_id, "kind": it.kind, "title": title, "kind_line": line,
            "python": py, "ai": ai, "reason": it.reason, "decision": it.decision}


def _result_line(it: DraftProposalItem, drafts: list[dict], state: dict) -> Optional[str]:
    """Week TSS and band after this one change, from the same owners the accept path uses."""
    edit = rv._edit_of(it)
    after = rv.apply_to_rows(edit, drafts)
    tss = sum(rv._row_tss(r, state.get("pace")) for r in after)
    tgt = state.get("target_tss")
    if not tgt:
        return f"week {tss:.0f} TSS"
    band = "in band" if rv.check_week(after, state) is None else "out of band"
    return f"week {tss:.0f} TSS · {band}"


def week_state(db: Session, user_id, week_start: date) -> dict[str, Any]:
    ws = monday(week_start)
    settings = settings_from_row(db.get(RevampLoadSettings, user_id))
    rows = db.query(PlannedSession).filter(
        PlannedSession.user_id == user_id, PlannedSession.planned_date >= ws,
        PlannedSession.planned_date <= ws + timedelta(days=6)).all()
    used = db.query(func.count(DraftProposal.id)).filter(
        DraftProposal.user_id == user_id, DraftProposal.week_start == ws).scalar() or 0
    out: dict[str, Any] = {
        "week_start": ws.isoformat(), "state": "none", "proposal_id": None, "changes": [], "dropped": 0,
        "used": int(used), "max": rw.MAX_PER_WEEK, "left": max(0, rw.MAX_PER_WEEK - int(used)),
        "enabled": rw._enabled(settings), "checked": bool(settings.get("ai_refine_checked")),
    }
    prop = db.query(DraftProposal).filter(
        DraftProposal.user_id == user_id, DraftProposal.week_start == ws,
        DraftProposal.status.in_(_LIVE)).order_by(DraftProposal.created_at.desc()).first()
    if prop is None:
        return out
    out["proposal_id"] = str(prop.id)
    drafts = [rv._dict(r) for r in rows if (r.plan_source or "") == "draft"]
    stale = prop.status == "stale" or (
        prop.status in ("ready", "partly_applied") and rw.base_hash(drafts) != prop.base_hash)
    if prop.status == "ready" and stale:
        prop.status = "stale"
        db.commit()
    if prop.status == "pending":
        out["state"] = "refining"
    elif prop.status == "failed":
        out["state"] = "failed"
    elif stale:
        out["state"] = "outdated"
    else:
        items = db.query(DraftProposalItem).filter(DraftProposalItem.proposal_id == prop.id).all()
        out["dropped"] = sum(1 for i in items if not i.valid)
        live = [i for i in items if i.valid and i.decision == "pending"
                and i.kind in ("pick", "day_swap", "exercise_swap")]
        by_id = {str(r["id"]): r for r in drafts}
        st = rv._state_for(db, user_id, ws, drafts) if live else {}
        seen: set = set()
        for i in live:
            d = _describe(i, by_id)
            key = i.group_id or str(i.id)
            if key in seen:
                d["member_ids"] = d.get("member_ids") or []
                continue
            seen.add(key)
            d["member_ids"] = [str(m.id) for m in live if (m.group_id or str(m.id)) == key]
            d["result"] = _result_line(i, drafts, st)
            out["changes"].append(d)
        out["state"] = "ready" if out["changes"] else "none"
    return out


def decide_keep(db: Session, user_id, proposal_id, item_ids: Optional[list]) -> dict:
    prop = db.get(DraftProposal, proposal_id)
    if prop is None or str(prop.user_id) != str(user_id):
        raise LookupError("proposal not found")
    pending = db.query(DraftProposalItem).filter(DraftProposalItem.proposal_id == prop.id,
                                                 DraftProposalItem.decision == "pending").all()
    want = {str(x) for x in item_ids} if item_ids is not None else None
    groups = {i.group_id for i in pending if want is not None and str(i.id) in want and i.group_id}
    now = datetime.now(timezone.utc)
    n = 0
    for it in pending:  # a linked group is kept as a unit
        if want is None or str(it.id) in want or (it.group_id and it.group_id in groups):
            it.decision, it.decided_at = "kept_python", now
            n += 1
    left = [i for i in db.query(DraftProposalItem).filter(DraftProposalItem.proposal_id == prop.id).all()
            if i.valid and i.decision == "pending"]
    if not left and prop.status in ("ready", "stale", "failed"):
        prop.status = "dismissed"
    db.commit()
    return {"kept": n, "status": prop.status}
