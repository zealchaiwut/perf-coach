"""V3 season, load plan, and plan-settings APIs."""
from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.auth import resolve_user
from backend.db import engine
from backend.services.draft_session_options import OptionError as _OptionError
from backend.models import Race, User
from backend.services.season import season_payload
from backend.services.season_overview import build_overview, write_ui
from backend.services.v3_load_plan import (
    apply_load_plan,
    merge_v3_settings,
    plan_from_user,
    settings_from_row,
    week_from_applied,
)
from backend.utils.time import today_bangkok
from backend.models import RevampLoadSettings
from backend.services.weekly_rollup import normalize_week_start

router = APIRouter()


class _SettingsDraft(BaseModel):
    peak_ctl: Optional[float] = None
    max_ramp_ctl: Optional[float] = None
    easier_every: Optional[int] = None
    easier_pct: Optional[float] = None
    a_taper_factors: Optional[list[float]] = None
    b_mini_taper_days: Optional[int] = None
    b_mini_taper_pct: Optional[float] = None
    recovery_after_a_days: Optional[int] = None
    recovery_after_b_days: Optional[int] = None
    day_roles: Optional[list[str]] = None
    hours_available: Optional[float] = None
    strength_count: Optional[int] = None
    run_tss_band_pct: Optional[float] = None
    easy_min_minutes: Optional[int] = None
    recovery_easy_min_minutes: Optional[int] = None
    long_min_minutes: Optional[int] = None
    long_recent_pct: Optional[float] = None
    long_reduced_min_minutes: Optional[int] = None
    long_run_share_max: Optional[float] = None
    plyo_count: Optional[int] = None
    blocked_ranges: Optional[list[dict[str, Any]]] = None
    c_train_through: Optional[bool] = None
    guardrail_mult: Optional[float] = None
    hard_days_apart_hours: Optional[int] = None
    min_run_days: Optional[int] = None
    quality_types: Optional[list[str]] = None  # [] = let the phase decide
    gym_after_run_days: Optional[list[int]] = None
    base_allow_quality: Optional[bool] = None
    base_quality_type: Optional[str] = None
    warn_marathon_weeks: Optional[int] = None
    warn_a_weeks: Optional[int] = None
    warn_half_weeks: Optional[int] = None
    warn_many_weeks: Optional[int] = None
    warn_many_count: Optional[int] = None
    warn_easy_c_days: Optional[int] = None
    ai_refine_enabled: Optional[bool] = None
    ai_refine_checked: Optional[bool] = None
    ai_read_notes: Optional[bool] = None


class _PreviewDraft(_SettingsDraft):
    # Unsaved race edit: shown on the plan, never written (the session is not committed).
    race_id: Optional[str] = None
    race_recovery_days: Optional[int] = None


def _check_advanced(draft: dict[str, Any]) -> None:
    n = draft.get("min_run_days")
    if n is not None and not 1 <= int(n) <= 7:
        raise HTTPException(status_code=422, detail={"field": "min_run_days", "error": "1 to 7"})
    roles = draft.get("day_roles")
    if roles is not None and (len(roles) != 7 or sum(1 for r in roles if r == "quality") > 2):
        raise HTTPException(status_code=422, detail={"field": "day_roles", "error": "7 days, at most 2 quality days"})
    qt = draft.get("quality_types")
    if qt:
        from backend.services.ladder_state import LADDER_SLOTS

        bad = [q for q in qt if q not in LADDER_SLOTS]
        if bad:
            raise HTTPException(status_code=422, detail={"field": "quality_types", "error": "one of %s" % list(LADDER_SLOTS)})
    bq = draft.get("base_quality_type")
    if bq is not None and bq not in ("hills", "threshold"):
        raise HTTPException(status_code=422, detail={"field": "base_quality_type", "error": "hills or threshold"})
    from backend.services.race_warnings import WARN_DEFAULTS

    for k in WARN_DEFAULTS:
        v = draft.get(k)
        hi = 20 if k == "warn_many_count" else (60 if k == "warn_easy_c_days" else 26)
        if v is not None and not 0 <= int(v) <= hi:
            raise HTTPException(status_code=422, detail={"field": k, "error": f"0 to {hi}"})
    g = draft.get("gym_after_run_days")
    if g is not None and any(not 0 <= int(d) <= 6 for d in g):
        raise HTTPException(status_code=422, detail={"field": "gym_after_run_days", "error": "0 to 6"})


def _check_blocked(draft: dict[str, Any]) -> None:
    _check_advanced(draft)
    from backend.services.v3_load_plan import validate_blocked_ranges

    err = validate_blocked_ranges(draft.get("blocked_ranges"))
    if err:
        raise HTTPException(status_code=422, detail=err)


def _today_q(raw: Optional[str]) -> date:
    if not raw:
        return today_bangkok()
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        raise HTTPException(status_code=422, detail={"field": "date", "error": "YYYY-MM-DD"})


@router.get("/api/trends")
def get_trends(range: Optional[str] = None, user: User = Depends(resolve_user)):
    from backend.models import LoadPlanWeek
    from backend.services.revamp_trends import normalize_range_key, trends_payload

    rk = normalize_range_key(range or "8w")
    today = today_bangkok()
    with Session(engine) as db:
        body = trends_payload(db, user.id, range_key=rk, today=today)
        planned = [
            {"week_start": w.week_start.isoformat(), "ctl_end": int(round(w.ctl_end or 0)), "target_tss": w.target_tss}
            for w in db.query(LoadPlanWeek).filter(LoadPlanWeek.user_id == user.id).order_by(LoadPlanWeek.week_start).all()
        ]
        body.setdefault("fitness", {})["planned_ctl"] = planned
        body["planned_weeks"] = planned
        return JSONResponse(body)


@router.get("/api/v2/season/overview")
def get_season_overview(date_q: Optional[str] = None, user: User = Depends(resolve_user)):
    from fastapi.encoders import jsonable_encoder

    from backend.services import home_cache
    from backend.services.season_overview import timed_build_overview

    today = _today_q(date_q)

    def _compute():
        with Session(engine) as db:
            return jsonable_encoder(timed_build_overview(db, user.id, today=today))

    # #2215: durable SWR snapshot; the day key carries the requested date.
    data, age = home_cache.get_swr(user.id, today.isoformat(), _compute, key=home_cache.SNAPSHOT_KEY_SEASON, write_async=True)
    return JSONResponse(data, headers={"X-Snapshot-Age": str(int(age))})


@router.get("/api/v2/season/strip")
def get_season_strip(week: Optional[str] = None, date_q: Optional[str] = None, user: User = Depends(resolve_user)):
    """#2279 Week board load strip: the Season overview's weeks around the viewed week (same cached payload as
    the Season chart) plus the viewed week opened Mon-Sun with draft TSS per day."""
    from fastapi.encoders import jsonable_encoder

    from backend.services import home_cache
    from backend.services.season_overview import _week_block, strip_from_overview, timed_build_overview
    from backend.services.weekly_rollup import normalize_week_start

    today = _today_q(date_q)
    try:
        ws = normalize_week_start(date.fromisoformat(week[:10])) if week else normalize_week_start(today)
    except ValueError:
        raise HTTPException(status_code=422, detail="week must be YYYY-MM-DD")

    def _compute():
        with Session(engine) as db:
            return jsonable_encoder(timed_build_overview(db, user.id, today=today))

    overview, _age = home_cache.get_swr(user.id, today.isoformat(), _compute, key=home_cache.SNAPSHOT_KEY_SEASON, write_async=True)
    with Session(engine) as db:
        opened = _week_block(db, user.id, ws, today)
    return JSONResponse(jsonable_encoder(strip_from_overview(overview, ws, opened)))


class _SeasonUi(BaseModel):
    show_c_race_targets: Optional[bool] = None
    show_completed_races: Optional[bool] = None
    goal_check_keep: Optional[dict[str, Any]] = None


@router.patch("/api/v2/season/ui")
def patch_season_ui(body: _SeasonUi, user: User = Depends(resolve_user)):
    patch = body.model_dump(exclude_none=True)
    with Session(engine) as db:
        ui = write_ui(db, user.id, patch)
        db.commit()
        return JSONResponse({"ui": ui})


@router.get("/api/season")
def get_season(date_q: Optional[str] = None, user: User = Depends(resolve_user)):
    today = _today_q(date_q)
    with Session(engine) as db:
        row = db.get(RevampLoadSettings, user.id)
        settings = settings_from_row(row)
        return JSONResponse(season_payload(db, user.id, today=today, settings=settings))


@router.get("/api/load-plan")
def get_load_plan(
    date_q: Optional[str] = None,
    week: Optional[str] = None,
    user: User = Depends(resolve_user),
):
    today = _today_q(date_q)
    with Session(engine) as db:
        if week:
            try:
                ws = date.fromisoformat(str(week)[:10])
            except ValueError:
                raise HTTPException(status_code=422, detail={"field": "week", "error": "YYYY-MM-DD"})
            applied = week_from_applied(db, user.id, ws)
            if applied is not None:
                return JSONResponse({"week": applied, "source": "applied"})
        plan = plan_from_user(db, user.id, today=today)
        if week:
            ws = normalize_week_start(date.fromisoformat(str(week)[:10]))
            for row in plan.get("weeks") or []:
                if row["week_start"] == ws:
                    return JSONResponse({"week": {**row, "week_start": ws.isoformat()}, "source": "preview"})
            raise HTTPException(status_code=404, detail="week not in plan")
        serial = dict(plan)
        serial["weeks"] = [
            {**w, "week_start": w["week_start"].isoformat(), "week_end": w["week_end"].isoformat()}
            for w in plan.get("weeks") or []
        ]
        return JSONResponse(serial)


@router.post("/api/load-plan/preview")
def preview_load_plan(body: _PreviewDraft, user: User = Depends(resolve_user)):
    draft = body.model_dump(exclude_none=True, exclude={"race_id", "race_recovery_days"})
    _check_blocked(draft)
    with Session(engine) as db:
        base_plan = None
        if body.race_id and body.race_recovery_days is not None:
            base_plan = plan_from_user(db, user.id, draft_settings=draft)
        if body.race_id and body.race_recovery_days is not None:
            try:
                rid = uuid.UUID(body.race_id)
            except ValueError:
                raise HTTPException(status_code=400, detail="invalid race_id")
            race = db.get(Race, rid)
            if race is not None and race.user_id == user.id:
                race.recovery_days = max(0, min(28, int(body.race_recovery_days)))
        plan = plan_from_user(db, user.id, draft_settings=draft)
        serial = dict(plan)
        serial["weeks"] = [
            {**w, "week_start": w["week_start"].isoformat(), "week_end": w["week_end"].isoformat()}
            for w in plan.get("weeks") or []
        ]
        if base_plan is not None:
            from backend.services.v3_load_plan import changed_days

            serial["changed_days"] = changed_days(base_plan, plan)
        return JSONResponse(serial)


@router.post("/api/load-plan/apply")
def apply_plan(body: _SettingsDraft, user: User = Depends(resolve_user)):
    draft = body.model_dump(exclude_none=True)
    _check_blocked(draft)
    with Session(engine) as db:
        plan = apply_load_plan(db, user.id, draft_settings=draft or None, persist_settings=bool(draft))
        db.commit()
        serial = dict(plan)
        serial["weeks"] = [
            {**w, "week_start": w["week_start"].isoformat(), "week_end": w["week_end"].isoformat()}
            for w in plan.get("weeks") or []
        ]
        return JSONResponse(serial)


@router.get("/api/plan-settings")
def get_plan_settings(user: User = Depends(resolve_user)):
    with Session(engine) as db:
        row = db.get(RevampLoadSettings, user.id)
        settings = settings_from_row(row)
        from backend.services.v3_load_plan import _live_ctl

        return JSONResponse(
            {
                "settings": settings,
                "starting_ctl": _live_ctl(db, user.id, today_bangkok()),
                "has_row": row is not None,
            }
        )


class _WeekDraftIn(BaseModel):
    week: Optional[str] = None
    keep_user: bool = True
    options: Optional[dict] = None  # #2334 guided-draft options for this week only; None = quick draft


def _option_error(e) -> HTTPException:
    return HTTPException(status_code=422, detail={"field": getattr(e, "field", None), "reason": str(e)})


@router.post("/api/week-draft/preview")
def preview_week_draft(body: _WeekDraftIn, user: User = Depends(resolve_user)):
    from backend.services.week_draft import preview_week

    ws = _today_q(body.week)
    with Session(engine) as db:
        try:
            return JSONResponse(preview_week(db, user.id, ws, keep_user=body.keep_user, options=body.options))
        except _OptionError as e:
            raise _option_error(e)


@router.post("/api/week-draft/refine")
def refine_week_draft_endpoint(body: _WeekDraftIn, user: User = Depends(resolve_user)):
    """#2285: queue an AI refinement proposal. 429 at 4/week, 409 when AI refinement is off."""
    from backend.services.refine_week_draft import MAX_PER_WEEK, RefineDisabled, RefineLimit, request_refinement

    ws = _today_q(body.week)
    with Session(engine) as db:
        try:
            out = request_refinement(db, user.id, ws)
        except RefineDisabled as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except RefineLimit as exc:
            return JSONResponse({"detail": str(exc), "count": exc.count, "max": MAX_PER_WEEK}, status_code=429)
        return JSONResponse(out, status_code=200 if out.get("cached") else 202)


# ---- #2315 refine one session with AI --------------------------------------------------

class _SessionRefineIn(BaseModel):
    allow_move: bool = False


@router.get("/api/session-refine/availability")
def session_refine_availability(week: Optional[str] = None, user: User = Depends(resolve_user)):
    from backend.services.refine_session import availability

    with Session(engine) as db:
        return JSONResponse(availability(db, user.id, _today_q(week)))


@router.post("/api/session-refine/{ps_id}")
def refine_one_session(ps_id: str, body: _SessionRefineIn, user: User = Depends(resolve_user)):
    from backend.services import refine_session as rs
    from backend.services.refine_week_draft import MAX_PER_WEEK, RefineDisabled, RefineLimit

    with Session(engine) as db:
        try:
            return JSONResponse(rs.refine_session(db, user.id, ps_id, allow_move=body.allow_move))
        except LookupError:
            raise HTTPException(status_code=404, detail="session not found")
        except (RefineDisabled, rs.SessionNotRefinable) as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except RefineLimit as exc:
            return JSONResponse({"detail": str(exc), "count": exc.count, "max": MAX_PER_WEEK}, status_code=429)


@router.post("/api/session-refine/proposal/{pid}/accept")
def accept_session_refine(pid: str, user: User = Depends(resolve_user)):
    from backend.services import refine_session as rs
    from backend.services.refinement_validation import ProposalStale

    with Session(engine) as db:
        try:
            return JSONResponse(rs.accept_proposal(db, user.id, _proposal_uuid(pid)))
        except LookupError:
            raise HTTPException(status_code=404, detail="proposal not found")
        except ProposalStale as exc:
            raise HTTPException(status_code=409, detail=str(exc))


@router.post("/api/session-refine/proposal/{pid}/keep")
def keep_session_refine(pid: str, user: User = Depends(resolve_user)):
    from backend.services import refine_session as rs

    with Session(engine) as db:
        try:
            return JSONResponse(rs.keep_proposal(db, user.id, _proposal_uuid(pid)))
        except LookupError:
            raise HTTPException(status_code=404, detail="proposal not found")


@router.get("/api/week-draft/proposal")
def get_week_proposal(week: Optional[str] = None, user: User = Depends(resolve_user)):
    """#2287: the AI refinement state for a week (none/refining/ready/outdated/failed) + its changes."""
    from backend.services.proposal_view import week_state

    with Session(engine) as db:
        return JSONResponse(week_state(db, user.id, _today_q(week)))


class _DecideIn(BaseModel):
    item_ids: Optional[list[str]] = None  # None = every pending change


def _proposal_uuid(pid: str) -> uuid.UUID:
    try:
        return uuid.UUID(pid)
    except ValueError:
        raise HTTPException(status_code=400, detail="bad proposal id")


@router.post("/api/week-draft/proposal/{pid}/accept")
def accept_week_proposal(pid: str, body: _DecideIn, user: User = Depends(resolve_user)):
    from backend.services.refinement_validation import ProposalStale, accept_proposal

    with Session(engine) as db:
        try:
            return JSONResponse(accept_proposal(db, user.id, _proposal_uuid(pid), body.item_ids))
        except LookupError:
            raise HTTPException(status_code=404, detail="proposal not found")
        except ProposalStale as exc:
            raise HTTPException(status_code=409, detail=str(exc))


@router.post("/api/week-draft/proposal/{pid}/keep")
def keep_week_proposal(pid: str, body: _DecideIn, user: User = Depends(resolve_user)):
    from backend.services.proposal_view import decide_keep

    with Session(engine) as db:
        try:
            return JSONResponse(decide_keep(db, user.id, _proposal_uuid(pid), body.item_ids))
        except LookupError:
            raise HTTPException(status_code=404, detail="proposal not found")


@router.post("/api/week-draft")
def apply_week_draft(body: _WeekDraftIn, user: User = Depends(resolve_user)):
    from backend.services.week_draft import apply_draft

    ws = _today_q(body.week)
    with Session(engine) as db:
        try:
            out = apply_draft(db, user.id, ws, keep_user=body.keep_user, options=body.options)
        except _OptionError as e:
            db.rollback()
            raise _option_error(e)
        db.commit()
        return JSONResponse(out)


@router.get("/api/week-draft/defaults")
def week_draft_defaults(week: Optional[str] = None, user: User = Depends(resolve_user)):
    """#2334: the starting answers of the guided draft: what quick draft would use for this week."""
    from backend.services.draft_session_options import defaults

    ws = _today_q(week)
    with Session(engine) as db:
        return JSONResponse(defaults(db, user.id, ws))


class _PriorityIn(BaseModel):
    slot: str
    step: str
    week: Optional[str] = None  # None = the next draft; a date = that week only


@router.post("/api/plan/session-priority")
def add_session_priority(body: _PriorityIn, user: User = Depends(resolve_user)):
    """#2334 Add to plan. Next draft: store the priority. A given week: store it and propose the change as a draft
    (it replaces a drafted quality session, never a kept, coach or done one; a kept-only week offers next draft)."""
    from backend.services import session_priority as sp
    from backend.services.week_draft import preview_week, persist_draft, monday

    try:
        sp.validate(body.slot, body.step)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    with Session(engine) as db:
        if body.week is None:
            out = {"priority": sp.set_priority(db, user.id, body.slot, body.step), "proposed": False}
            db.commit()
            return JSONResponse(out)
        ws = monday(_today_q(body.week))
        try:
            out = sp.propose_for_week(db, user.id, ws, body.slot, body.step)
        except sp.PriorityRefused as e:
            db.rollback()
            return JSONResponse({"proposed": False, "reason": e.reason, "offer": e.offer}, status_code=409)
        db.commit()
        return JSONResponse(out)


@router.get("/api/plan/session-priority/options")
def session_priority_options(slot: str, step: str, week: Optional[str] = None, user: User = Depends(resolve_user)):
    """#2336 the Add to plan popover: what "This week" would replace, or why it is not possible. Changes nothing."""
    from backend.services import session_priority as sp
    from backend.services.week_draft import monday

    try:
        sp.validate(slot, step)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    ws = monday(_today_q(week))
    with Session(engine) as db:
        out = sp.this_week_option(db, user.id, ws, slot, step)
        db.rollback()
        return JSONResponse({"next_draft": {"available": True}, "this_week": out})


@router.delete("/api/plan/session-priority")
def undo_session_priority(user: User = Depends(resolve_user)):
    from backend.services import session_priority as sp

    with Session(engine) as db:
        cleared = sp.clear_priority(db, user.id)
        db.commit()
        return JSONResponse({"cleared": cleared})


@router.put("/api/plan-settings")
def put_plan_settings(body: _SettingsDraft, user: User = Depends(resolve_user)):
    draft = body.model_dump(exclude_none=True)
    _check_blocked(draft)
    with Session(engine) as db:
        plan = apply_load_plan(db, user.id, draft_settings=draft, persist_settings=True)
        db.commit()
        serial = dict(plan)
        serial["weeks"] = [
            {**w, "week_start": w["week_start"].isoformat(), "week_end": w["week_end"].isoformat()}
            for w in plan.get("weeks") or []
        ]
        return JSONResponse({"saved": True, "plan": serial, "settings": merge_v3_settings({**settings_from_row(db.get(RevampLoadSettings, user.id)), **draft})})
