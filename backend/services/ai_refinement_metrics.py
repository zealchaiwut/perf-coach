"""Admin log + 4-week metrics for AI refinement (#2289 U-5).

Pure functions (``kept_unchanged_share``, ``accept_rate_by_kind``, ``outcome_summary``)
take plain dicts so they unit-test without a DB; ``job_log`` / ``metrics`` do the
(non-looping) queries. Also owns the global kill switch (``app_config`` key).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from backend.models import (
    DraftProposal, DraftProposalItem, PlannedSession, User, Workout, WorkoutFeel,
)

KILL_SWITCH_KEY = "ai_refinement_enabled"  # app_config value: "0"/"false" = off for everyone
WINDOW_WEEKS = 4
DONE = ("done_auto", "done_manual")
TERMINAL = DONE + ("missed", "missed_auto", "missed_manual", "skipped")


def refinement_globally_enabled() -> bool:
    """False only when an admin switched refinement off. Fails open if config is unreadable."""
    try:
        from backend.services.app_config import get_app_config
        return get_app_config(KILL_SWITCH_KEY, "1").strip().lower() not in ("0", "false", "off", "no")
    except Exception:
        return True


def set_globally_enabled(on: bool) -> None:
    from backend.services.app_config import set_app_config
    set_app_config(KILL_SWITCH_KEY, "1" if on else "0")


def _rate(num: int, den: int) -> Optional[float]:
    return round(num / den, 3) if den else None


def accept_rate_by_kind(items: list[dict]) -> dict[str, dict]:
    """items: {kind, valid, decision}. Rate = accepted / valid proposed, per edit kind."""
    out: dict[str, dict] = {}
    for it in items:
        d = out.setdefault(it["kind"], {"proposed": 0, "valid": 0, "accepted": 0})
        d["proposed"] += 1
        if it.get("valid"):
            d["valid"] += 1
            if it.get("decision") == "accepted":
                d["accepted"] += 1
    for d in out.values():
        d["accept_rate"] = _rate(d["accepted"], d["valid"])
    return out


def kept_unchanged_share(sessions: list[dict]) -> dict:
    """sessions: {status, edited_after} for one cohort. Share of finished sessions
    (done or missed/skipped) that were done without being edited after the baseline."""
    finished = [s for s in sessions if s.get("status") in TERMINAL]
    kept = [s for s in finished if s["status"] in DONE and not s.get("edited_after")]
    return {"finished": len(finished), "kept_unchanged": len(kept),
            "share": _rate(len(kept), len(finished))}


def _avg(xs: list) -> Optional[float]:
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None


def outcome_summary(sessions: list[dict]) -> dict:
    """sessions: {execution_pct, rpe, planned_rpe}. Mean execution % and RPE minus plan."""
    deltas = [s["rpe"] - s["planned_rpe"] for s in sessions
              if s.get("rpe") is not None and s.get("planned_rpe") is not None]
    return {"n": len(sessions),
            "avg_execution_pct": _avg([s.get("execution_pct") for s in sessions]),
            "avg_rpe_vs_plan": _avg(deltas)}


def job_log(db: Session, *, limit: int = 100) -> list[dict]:
    """Newest refinement jobs with edit counts, in two queries (no per-row query)."""
    P, I = DraftProposal, DraftProposalItem
    rows = (db.query(P, User.name).join(User, User.id == P.user_id)
            .order_by(P.created_at.desc()).limit(limit).all())
    ids = [p.id for p, _ in rows]
    counts: dict = {}
    if ids:
        for pid, n, v, a in (db.query(
                I.proposal_id, func.count(I.id),
                func.sum(case((I.valid.is_(True), 1), else_=0)),
                func.sum(case((I.decision == "accepted", 1), else_=0)))
                .filter(I.proposal_id.in_(ids)).group_by(I.proposal_id).all()):
            counts[pid] = (int(n or 0), int(v or 0), int(a or 0))
    out = []
    for p, uname in rows:
        n, v, a = counts.get(p.id, (0, 0, 0))
        out.append({
            "id": str(p.id), "user": uname, "user_id": str(p.user_id),
            "week_start": p.week_start.isoformat(), "status": p.status, "model": p.model,
            "latency_ms": p.latency_ms, "tokens_in": p.tokens_in, "tokens_out": p.tokens_out,
            "error": p.error, "created_at": p.created_at.isoformat() if p.created_at else None,
            "edits_proposed": n, "edits_valid": v, "edits_accepted": a})
    return out


def _session_dict(ps: PlannedSession, wk: Optional[Workout], rpe: Optional[int], baseline) -> dict:
    v2 = ps.session_v2 or {}
    ex = (wk.execution if wk is not None else None) or {}
    edited = bool(ps.updated_at and baseline and ps.updated_at > baseline)
    return {"status": ps.status, "edited_after": edited, "execution_pct": ex.get("execution_pct"),
            "rpe": rpe, "planned_rpe": v2.get("rpe") if isinstance(v2.get("rpe"), int) else None}


def metrics(db: Session, *, today: Optional[date] = None) -> dict:
    """Over the last 4 weeks: AI-accepted vs Python sessions, and accept rate per edit kind."""
    today = today or datetime.now(timezone.utc).date()
    since = today - timedelta(weeks=WINDOW_WEEKS)
    P, I = DraftProposal, DraftProposalItem
    props = {p.id: p for p in db.query(P).filter(P.week_start >= since).all()}
    items = db.query(I).filter(I.proposal_id.in_(list(props))).all() if props else []
    kinds = accept_rate_by_kind([{"kind": i.kind, "valid": i.valid, "decision": i.decision} for i in items])

    # AI-accepted session ids (pick / exercise_swap carry a planned-session id) and baselines.
    ai_base: dict[str, Any] = {}
    for i in items:
        if i.decision == "accepted" and i.kind in ("pick", "exercise_swap"):
            for ref in i.session_refs or []:
                ai_base[str(ref)] = i.decided_at
    weeks = {(p.user_id, p.week_start): p.created_at for p in props.values()}
    sessions: list[PlannedSession] = []
    if weeks:
        uids = {u for u, _ in weeks}
        sessions = (db.query(PlannedSession).filter(
            PlannedSession.user_id.in_(uids), PlannedSession.planned_date >= since,
            PlannedSession.planned_date <= today, PlannedSession.session_type != "rest").all())
    wids = [s.matched_workout_id for s in sessions if s.matched_workout_id]
    wks = {w.id: w for w in db.query(Workout).filter(Workout.id.in_(wids)).all()} if wids else {}
    rpes: dict = {}
    if wids:
        for wid, r in db.query(WorkoutFeel.workout_id, WorkoutFeel.rpe_1_to_10).filter(
                WorkoutFeel.workout_id.in_(wids)).all():
            rpes[wid] = r
    ai, py = [], []
    for s in sessions:
        wk_start = s.planned_date - timedelta(days=s.planned_date.weekday())
        created = weeks.get((s.user_id, wk_start))
        if created is None:
            continue
        sid = str(s.id)
        d = _session_dict(s, wks.get(s.matched_workout_id), rpes.get(s.matched_workout_id),
                          ai_base[sid] if sid in ai_base else created)
        (ai if sid in ai_base else py).append(d)
    done = lambda xs: [x for x in xs if x["status"] in DONE]  # noqa: E731
    return {"window_weeks": WINDOW_WEEKS, "since": since.isoformat(),
            "ai_accepted": {"kept": kept_unchanged_share(ai), "outcomes": outcome_summary(done(ai))},
            "python": {"kept": kept_unchanged_share(py), "outcomes": outcome_summary(done(py))},
            "accept_rate_by_kind": kinds}
