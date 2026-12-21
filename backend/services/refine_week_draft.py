"""AI refinement of a week's Python draft, saved as a proposal (#2285 U-1).

A fixed pipeline with one model call: context (Python) -> options (layer 2) -> one
``llm.complete_structured`` call (DraftEdits schema, fast tier, 8 s timeout) ->
validate (draft_options.validate_edit) -> save a ``ready`` proposal. The Python
draft is never touched. A timeout or bad JSON sets status ``failed``.
The optional repair call sits behind ``REFINE_REPAIR_ENABLED`` (off by default).
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as _Timeout
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.models import (
    DraftProposal, DraftProposalItem, PlannedSession, Workout, WorkoutFeel, WeeklyCheckIn,
    RevampLoadSettings,
)
from backend.services import draft_options, job_queue, llm
from backend.services.draft_edits_schema import DRAFT_EDITS_SCHEMA
from backend.services.v3_load_plan import monday, settings_from_row, week_from_applied
from backend.utils.log import get_logger

_log = get_logger(__name__)

JOB_TYPE = "refine_week_draft"
MAX_PER_WEEK = 4
TIMEOUT_S = 8.0
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="refine-llm")

_SYSTEM = (
    "You refine a running week plan. Output ONLY structured edits. Never invent numbers: "
    "choose option ids, dates and exercise names exactly as offered. Each edit has a reason "
    "of at most 60 characters. Return an empty list when the plan is already good."
)


class RefineLimit(Exception):
    def __init__(self, count: int):
        super().__init__(f"{count} refinements this week (max {MAX_PER_WEEK})")
        self.count = count


class RefineDisabled(Exception):
    pass


def _row_dict(r: PlannedSession) -> dict:
    return {"id": str(r.id), "planned_date": r.planned_date, "session_type": r.session_type,
            "name": r.name, "session_v2": r.session_v2, "status": r.status}


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def base_hash(rows: list[dict]) -> str:
    """Hash of the week's draft rows; U-3 compares it to detect a stale proposal."""
    return _sha(sorted(([r["id"], str(r["planned_date"]), r["name"], r["session_v2"]] for r in rows), key=str))


def _enabled(settings: dict) -> bool:
    from backend.services.ai_refinement_metrics import refinement_globally_enabled
    return bool(settings.get("ai_refine_enabled")) and llm.llm_enabled() and refinement_globally_enabled()


def build_context(db: Session, user_id, ws: date, settings: dict, rows: list[dict]) -> dict[str, Any]:
    """Everything the model may see. Six fixed queries, none in a loop."""
    target = week_from_applied(db, user_id, ws) or {}
    prev = ws - timedelta(days=14)
    execs = db.query(Workout.workout_date, Workout.execution).filter(
        Workout.user_id == user_id, Workout.workout_date >= prev, Workout.workout_date < ws,
        Workout.execution.isnot(None)).all()
    rpes = db.query(WorkoutFeel.feel_date, WorkoutFeel.rpe_1_to_10).filter(
        WorkoutFeel.user_id == user_id, WorkoutFeel.feel_date >= prev, WorkoutFeel.feel_date < ws,
        WorkoutFeel.rpe_1_to_10.isnot(None)).all()
    ci = db.query(WeeklyCheckIn).filter(
        WeeklyCheckIn.user_id == user_id, WeeklyCheckIn.week_start.in_([ws, ws - timedelta(days=7)])).all()
    cur = next((c for c in ci if c.week_start == ws), None)
    last = next((c for c in ci if c.week_start != ws), None)
    ctx = {
        "week_start": ws.isoformat(),
        "phase": target.get("phase"), "phase_label": target.get("phase_label"),
        "target_tss": target.get("target_tss"),
        "last_2_weeks": {
            "execution": [{"date": str(d), "pct": (e or {}).get("execution_pct"), "step": (e or {}).get("step")}
                          for d, e in execs],
            "rpe": [{"date": str(d), "rpe": v} for d, v in rpes],
        },
        "next_week_block": ({"blocked": cur.next_blocked, "hours": float(cur.next_hours) if cur.next_hours is not None else None,
                             "soreness": cur.soreness, "focus": cur.focus} if cur else None),
        "equipment": settings.get("equipment"),
        "slots": [{"ref": r["id"], "date": str(r["planned_date"]), "name": r["name"],
                   "slot": (r["session_v2"] or {}).get("slot"),
                   "variant": (r["session_v2"] or {}).get("variant"),
                   "ladder_step": (r["session_v2"] or {}).get("ladder_step")} for r in rows],
    }
    if settings.get("ai_read_notes"):
        ctx["notes"] = (last.note if last and last.note else None)
    return ctx


def _prep(db: Session, user_id, week_start: date):
    ws = monday(week_start)
    settings = settings_from_row(db.get(RevampLoadSettings, user_id))
    rows = [_row_dict(r) for r in db.query(PlannedSession).filter(
        PlannedSession.user_id == user_id, PlannedSession.planned_date >= ws,
        PlannedSession.planned_date <= ws + timedelta(days=6),
        PlannedSession.plan_source == "draft").all()]
    ctx = build_context(db, user_id, ws, settings, rows)
    blocked: set = set()
    for rng in settings.get("blocked_ranges") or []:
        a, b = draft_options._d(rng.get("start") or rng.get("from")), draft_options._d(rng.get("end") or rng.get("to"))
        if a and b:
            blocked |= {a + timedelta(days=i) for i in range((b - a).days + 1)}
    opts = draft_options.build_options(rows, hard_hours=int(settings.get("hard_days_apart_hours") or 48), blocked=blocked)
    return ws, settings, rows, ctx, opts


def request_refinement(db: Session, user_id, week_start: date, *, enqueue: Callable = job_queue.enqueue) -> dict:
    """Gate, dedupe and queue a refinement. Raises RefineDisabled / RefineLimit (-> 429)."""
    ws, settings, rows, ctx, opts = _prep(db, user_id, week_start)
    if not _enabled(settings):
        raise RefineDisabled("ai_refine_enabled is off or LLM_COACH_ENABLED is not set")
    ih = _sha({"ctx": ctx, "opts": opts})
    cached = db.query(DraftProposal).filter(
        DraftProposal.user_id == user_id, DraftProposal.week_start == ws, DraftProposal.input_hash == ih,
        DraftProposal.status.in_(("pending", "ready"))).order_by(DraftProposal.created_at.desc()).first()
    if cached is not None:
        return {"proposal_id": str(cached.id), "status": cached.status, "cached": True}
    n = db.query(func.count(DraftProposal.id)).filter(
        DraftProposal.user_id == user_id, DraftProposal.week_start == ws).scalar() or 0
    if n >= MAX_PER_WEEK:
        raise RefineLimit(int(n))
    prop = DraftProposal(user_id=user_id, week_start=ws, base_hash=base_hash(rows), input_hash=ih, status="pending")
    db.add(prop)
    db.flush()
    pid = str(prop.id)
    db.commit()
    enqueue(JOB_TYPE, {"proposal_id": pid, "user_id": str(user_id), "week_start": ws.isoformat()},
            enqueued_by="web", dedupe_key=f"{JOB_TYPE}:{pid}")
    return {"proposal_id": pid, "status": "pending", "cached": False, "count": int(n) + 1}


def _call(ctx: dict, opts: dict, usage: dict) -> Optional[dict]:
    user = json.dumps({"context": ctx, "options": {k: opts[k] for k in ("slots", "swaps", "day_moves")}}, default=str)
    return llm.complete_structured(_SYSTEM, user, "DraftEdits", DRAFT_EDITS_SCHEMA, "fast",
                                   max_tokens=1200, usage_out=usage)


def _item(kind_edit: dict, err: Optional[str], opts: dict, group: Optional[str]) -> DraftProposalItem:
    k = kind_edit.get("kind")
    refs: list = []
    before = after = None
    if k == "pick":
        refs = [kind_edit.get("slot_ref")]
        cur = next((o for o in opts["slots"].get(kind_edit.get("slot_ref"), []) if o.get("current")), None)
        before, after = {"option_id": cur["id"] if cur else None}, {"option_id": kind_edit.get("option_id")}
    elif k == "day_swap":
        refs = [kind_edit.get("a"), kind_edit.get("b")]
        before, after = {"a": kind_edit.get("a"), "b": kind_edit.get("b")}, {"a": kind_edit.get("b"), "b": kind_edit.get("a")}
    elif k == "exercise_swap":
        refs = [kind_edit.get("session_ref")]
        before, after = {"exercise": kind_edit.get("from")}, {"exercise": kind_edit.get("to")}
    else:
        after = {f: kind_edit.get(f) for f in draft_options.KIND_FIELDS.get(k, ())}
    reason = kind_edit.get("reason")
    return DraftProposalItem(
        group_id=group, kind=str(k)[:20], session_refs=refs, before=before, after=after,
        reason=reason[:draft_options.REASON_MAX] if isinstance(reason, str) else None,
        valid=err is None, invalid_reason=err)


def run_refinement(db: Session, proposal_id, *, call: Optional[Callable] = None, timeout: float = TIMEOUT_S) -> str:
    """Execute one pending proposal. Returns the final status. Never raises on LLM failure."""
    prop = db.get(DraftProposal, uuid.UUID(str(proposal_id)))
    if prop is None or prop.status != "pending":
        return prop.status if prop else "missing"
    started = time.monotonic()

    def finish(status: str, error: Optional[str] = None, usage: Optional[dict] = None):
        prop.status, prop.error = status, error
        prop.latency_ms = int((time.monotonic() - started) * 1000)
        prop.finished_at = datetime.now(timezone.utc)
        if usage:
            prop.model, prop.tokens_in, prop.tokens_out = usage.get("model"), usage.get("tokens_in"), usage.get("tokens_out")
        db.commit()
        return status

    ws, settings, rows, ctx, opts = _prep(db, prop.user_id, prop.week_start)
    if not _enabled(settings):
        return finish("failed", "refinement disabled")
    usage: dict = {}
    fut = _pool.submit(call or _call, ctx, opts, usage)
    try:
        out = fut.result(timeout=timeout)
    except _Timeout:
        return finish("failed", f"timeout after {timeout:g}s")
    except Exception as exc:  # the LLM path must never raise into the worker
        return finish("failed", f"llm error: {exc}"[:500])
    if not isinstance(out, dict) or not isinstance(out.get("edits"), list):
        return finish("failed", "bad JSON from model", usage)
    for e in out["edits"]:
        if not isinstance(e, dict):
            continue
        err = draft_options.validate_edit(e, opts, ws)
        if err:
            _log.info("refine edit rejected: %s", err, extra={"kind": e.get("kind")})
        group = str(uuid.uuid4())[:8] if e.get("kind") == "day_swap" else None
        it = _item(e, err, opts, group)
        it.proposal_id = prop.id
        db.add(it)
    status = finish("ready", None, usage)
    _log.info("refine proposal ready", extra={"proposal_id": str(prop.id)})  # notice event: U-3 reads status=ready
    return status
