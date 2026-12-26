"""Planned-session editor context (revamp P3-8)."""
from __future__ import annotations

import re
import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import PlanExercise, PlannedSession
from backend.services.plan_pattern_fill import _load_exercise_pool
from backend.services.plan_rules_engine import evaluate, summarize
from backend.services.revamp_load_plan import revamp_week_load
from backend.services.strength_tss import from_effort_time
from backend.services.revamp_load_plan import week_target_and_phase
from backend.services.weekly_rollup import normalize_week_start
from backend.utils.time import today_bangkok

RACE_WEEK_SAFE_GROUPS = frozenset(
    {"warmup", "mobility", "drills", "cooldown", "bodyweight", "isometric", "accessories"}
)


def _session_tss_estimate(session_type: str, structure: Optional[dict]) -> float:
    structure = structure if isinstance(structure, dict) else {}
    if structure.get("target_tss") is not None:
        try:
            return float(structure["target_tss"])
        except (TypeError, ValueError):
            pass
    dur = structure.get("duration_minutes") or structure.get("duration_min")
    eff = structure.get("effort") or structure.get("target_effort") or 5
    try:
        dur_f = float(dur) if dur is not None else 30.0
        eff_i = int(eff)
    except (TypeError, ValueError):
        dur_f, eff_i = 30.0, 5
    if session_type in ("strength", "plyo", "mobility", "drills"):
        return float(from_effort_time(duration_min=dur_f, effort=eff_i).get("tss") or 0)
    return float(structure.get("estimated_tss") or 0)


def _day_planned_tss(session: Session, user_id: uuid.UUID, planned_date: date, *, exclude_id: Optional[uuid.UUID] = None, baseline: Any = None) -> float:
    from backend.services.training_load import estimate_historical_pace_and_tss, estimate_planned_session_metrics

    if baseline is None:
        baseline = estimate_historical_pace_and_tss(user_id, session)
    rows = (
        session.query(PlannedSession)
        .filter(
            PlannedSession.user_id == user_id,
            PlannedSession.planned_date == planned_date,
            PlannedSession.status.notin_(("missed", "skipped")),
        )
        .all()
    )
    total = 0.0
    for p in rows:
        if exclude_id and p.id == exclude_id:
            continue
        est = estimate_planned_session_metrics(baseline, p.session_type, p.structure)
        total += float(est.get("estimated_tss") or 0)
    return round(total, 1)


def _library_delta_tss(ex: dict) -> float:
    sets = int(ex.get("default_sets") or 3)
    weight = float(ex.get("tss_weight") or 1.0)
    return round(sets * weight * 2.5, 1)


_LIB_CACHE: dict[str, Any] = {"rows": None, "etag": None}


def invalidate_exercise_library() -> None:
    """Drop the in-memory library cache (call when the exercise pool is edited)."""
    _LIB_CACHE["rows"] = None
    _LIB_CACHE["etag"] = None


def exercise_library(session: Session) -> tuple[list[dict[str, Any]], str]:
    """Light pool listing, no rule evaluation. Cached in memory; returns (rows, etag)."""
    if _LIB_CACHE["rows"] is not None:
        return _LIB_CACHE["rows"], _LIB_CACHE["etag"]
    import hashlib
    import json

    rows: list[dict[str, Any]] = []
    for ex in _load_exercise_pool(session):
        groups = ex.get("groups") or []
        if isinstance(groups, str):
            groups = [groups]
        rows.append(
            {
                "name": ex.get("name"),
                "groups": groups,
                "focus_tags": ex.get("focus_tags") or [],
                "default_sets": ex.get("default_sets"),
                "default_reps": ex.get("default_reps"),
                "default_load": ex.get("default_load"),
                "tss_weight": float(ex.get("tss_weight") or 1.0),
                "race_week_safe": any(g in RACE_WEEK_SAFE_GROUPS for g in groups),
                "week_delta_tss": _library_delta_tss(ex),
            }
        )
    rows.sort(key=lambda r: r["name"] or "")
    etag = '"' + hashlib.sha1(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()[:16] + '"'
    _LIB_CACHE["rows"], _LIB_CACHE["etag"] = rows, etag
    return rows, etag


def library_for_planned_editor(session: Session, *, race_week: bool = False) -> list[dict[str, Any]]:
    rows = list(exercise_library(session)[0])
    if race_week:
        rows.sort(key=lambda r: (0 if r["race_week_safe"] else 1, r["name"] or ""))
    return rows


_FOCUS_RE = re.compile(r"\b(lower|upper|full|core)\b")


def pattern_focus_of(structure: Optional[dict], row_subtype: Any = None) -> str:
    """Session focus (lower/upper/full/core) from the plan pattern stamped on the structure."""
    st = structure or {}
    for v in (st.get("pattern_subtype"), st.get("subtype"), st.get("pattern_name"), row_subtype):
        m = _FOCUS_RE.search(str(v or "").lower().replace("_", " "))
        if m:
            return m.group(1)
    return ""


def _starter(session: Session, user_id: uuid.UUID, today: date) -> dict:
    from backend.services import session_starter

    return session_starter.starter_inputs(session, user_id, today)


def planned_editor_context(
    session: Session,
    user_id: uuid.UUID,
    *,
    planned_date: date,
    session_id: Optional[uuid.UUID] = None,
    week_start: Optional[date] = None,
    draft: Optional[dict] = None,
) -> dict[str, Any]:
    today = today_bangkok()
    ws = normalize_week_start(week_start or planned_date)
    row = None
    if session_id:
        row = (
            session.query(PlannedSession)
            .filter(PlannedSession.id == session_id, PlannedSession.user_id == user_id)
            .one_or_none()
        )
    # #2413 a new session has no kind until the user picks a type: never guess
    session_type = (draft or {}).get("session_type") or (row.session_type if row else None)
    from backend.services.session_exercises import ensure_blocks

    structure = ensure_blocks((draft or {}).get("structure") or (row.structure if row else {}) or {})
    name = (draft or {}).get("name") or (row.name if row else "")
    source = (row.plan_source if row else "support") or "support"
    sess_tss = _session_tss_estimate(session_type or "", structure)
    # Computed once per request, then handed to everything below.
    from backend.services import revamp_plan_settings as _rps
    from backend.services.training_load import estimate_historical_pace_and_tss

    pctx = _rps.plan_context(session, user_id, today=today)
    chronic = pctx["chronic_baseline"] if pctx else None
    raw_meta = week_target_and_phase(
        user_id, ws, session=session, chronic_baseline=chronic,
        settings=pctx["settings"] if pctx else None, today=today, ctx=pctx,
    )
    meta = raw_meta or {}
    baseline = estimate_historical_pace_and_tss(user_id, session)
    day_tss = _day_planned_tss(session, user_id, planned_date, exclude_id=session_id, baseline=baseline)
    wl = (revamp_week_load(user_id, ws, session=session, today=today, ctx=pctx, meta=raw_meta) if raw_meta else {}) or {}
    week_planned = float(wl.get("planned_tss") or wl.get("planned_tss_training") or 0)
    week_target = wl.get("target_tss") or meta.get("target_tss")
    headroom = None
    if week_target is not None:
        headroom = round(float(week_target) - week_planned, 1)

    change = {
        "action": "create" if row is None else "edit",
        "session_id": str(session_id) if session_id else None,
        "planned_date": planned_date.isoformat(),
        "session_type": session_type,
        "structure": structure,
        "source": source,
        "estimated_tss": sess_tss,
    }
    rules = evaluate(user_id, change, session, meta=meta, chronic=chronic, baseline=baseline)
    library = library_for_planned_editor(session, race_week=(meta.get("phase") or "") == "race_week")
    from backend.services import session_schema as _ss

    v2 = getattr(row, "session_v2", None) if row is not None else None
    if row is None:
        v2 = None
    elif not (isinstance(v2, dict) and v2.get("sections")):
        try:
            v2 = _ss.convert_legacy(structure, kind=session_type if session_type in _ss.KINDS else "strength")
        except ValueError:
            v2 = {"schema_version": _ss.SCHEMA_VERSION, "kind": "strength", "sections": []}
    from backend.services import run_derive as _rd
    run_ctx = _rd.load_ctx(session, user_id)
    if v2 is None:
        est, run_derived = {"ok": False}, None
    else:
        est = _ss.validate_and_derive(v2, ctx=run_ctx)
        run_derived = _rd.derive_session(v2, run_ctx)  # #2322 pace / power / km, read-time
    if session_type == "strength" and est.get("ok") and (v2 or {}).get("sections"):
        sess_tss = float(est["tss"])  # #2130 one estimator: same total as card and drawer
    return {
        "mode": "planned",
        "session_v2": v2,
        "derived": run_derived,
        "estimate": {"minutes": est.get("duration_minutes"), "tss": est.get("tss")} if est.get("ok") else None,
        "target_rpe": (v2 or {}).get("target_rpe"),
        "planned_date": planned_date.isoformat(),
        "week_start": ws.isoformat(),
        "session_id": str(session_id) if session_id else None,
        "name": name,
        "session_type": session_type,
        "starter": None if row is not None else _starter(session, user_id, today),
        "plan_source": source,
        "structure": structure,
        "tiles": {
            "session_tss": sess_tss,
            "day_tss": round(day_tss + sess_tss, 1),
            "week_planned": week_planned,
            "week_target": week_target,
            "headroom": headroom,
        },
        "rules": {"level": summarize(rules), "results": rules},
        "library": library,
        "race_week": (meta.get("phase") or "") == "race_week",
        "pattern_focus": pattern_focus_of(structure),
    }