"""V-1 base blocks API: list / create / edit / delete, per-week targets, post-A-race suggestion."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.auth import resolve_user
from backend.db import engine
from backend.models import BaseBlock, Race, RevampLoadSettings, User
from backend.services import base_targets as bt
from backend.services.season import recovery_days_for
from backend.services.v3_load_plan import settings_from_row
from backend.utils.time import today_bangkok

router = APIRouter()


class _BlockIn(BaseModel):
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    label: Optional[str] = None
    targets: Optional[dict[str, Any]] = None
    week_overrides: Optional[dict[str, dict[str, Any]]] = None
    after_race_id: Optional[str] = None


def _d(raw: Optional[str], field: str) -> date:
    try:
        return date.fromisoformat(str(raw)[:10])
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail={"field": field, "error": "YYYY-MM-DD"})


def _clean_targets(raw: Optional[dict[str, Any]], field: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in (raw or {}).items():
        if k not in bt.TARGET_KEYS:
            raise HTTPException(status_code=422, detail={"field": field, "error": f"unknown target {k}"})
        if v is None:
            continue
        try:
            num = float(v)
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail={"field": f"{field}.{k}", "error": "number"})
        if num < 0 or (k == "run_count" and num > 7) or (k == "z2_minutes" and num > 1500) or (k in ("strides_sessions", "strength_sessions") and num > 7):
            raise HTTPException(status_code=422, detail={"field": f"{field}.{k}", "error": "out of range"})
        out[k] = num if k == "km" else int(round(num))
    return out


def _out(b: BaseBlock) -> dict[str, Any]:
    return {
        "id": str(b.id), "start_date": b.start_date.isoformat(), "end_date": b.end_date.isoformat(),
        "label": b.label, "targets": b.targets or {}, "week_overrides": b.week_overrides or {},
        "after_race_id": str(b.after_race_id) if b.after_race_id else None,
    }


def _apply(db: Session, user: User, b: BaseBlock, body: _BlockIn, *, creating: bool) -> None:
    if creating or body.start_date is not None:
        b.start_date = _d(body.start_date, "start_date")
    if creating or body.end_date is not None:
        b.end_date = _d(body.end_date, "end_date")
    if b.end_date < b.start_date:
        raise HTTPException(status_code=422, detail={"field": "end_date", "error": "on or after start_date"})
    if body.label is not None or creating:
        label = body.label or "Base"
        if label not in bt.BASE_LABELS:
            raise HTTPException(status_code=422, detail={"field": "label", "error": "Base or Off-season"})
        b.label = label
    if body.targets is not None:
        b.targets = _clean_targets(body.targets, "targets")
    if body.week_overrides is not None:
        b.week_overrides = {_d(k, "week_overrides").isoformat(): _clean_targets(v, "week_overrides") for k, v in body.week_overrides.items()}
    if body.after_race_id:
        try:
            rid = uuid.UUID(body.after_race_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="bad after_race_id")
        race = db.get(Race, rid)
        if race is None or race.user_id != user.id:
            raise HTTPException(status_code=404, detail="race not found")
        b.after_race_id = rid
    others = db.query(BaseBlock).filter(BaseBlock.user_id == user.id, BaseBlock.id != b.id).all() if b.id else db.query(BaseBlock).filter(BaseBlock.user_id == user.id).all()
    for o in others:
        if o.start_date <= b.end_date and o.end_date >= b.start_date:
            raise HTTPException(status_code=409, detail="overlaps another base block")


@router.get("/api/base-blocks")
def list_blocks(user: User = Depends(resolve_user)):
    with Session(engine) as db:
        return JSONResponse({"blocks": [_out(b) for b in bt.blocks_for_user(db, user.id)]})


@router.post("/api/base-blocks")
def create_block(body: _BlockIn, user: User = Depends(resolve_user)):
    with Session(engine) as db:
        b = BaseBlock(user_id=user.id, id=uuid.uuid4())
        _apply(db, user, b, body, creating=True)
        db.add(b)
        db.commit()
        return JSONResponse(_out(b), status_code=201)


def _get(db: Session, user: User, block_id: str) -> BaseBlock:
    try:
        bid = uuid.UUID(block_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="bad block id")
    b = db.get(BaseBlock, bid)
    if b is None or b.user_id != user.id:
        raise HTTPException(status_code=404, detail="base block not found")
    return b


@router.patch("/api/base-blocks/{block_id}")
def edit_block(block_id: str, body: _BlockIn, user: User = Depends(resolve_user)):
    with Session(engine) as db:
        b = _get(db, user, block_id)
        _apply(db, user, b, body, creating=False)
        db.commit()
        return JSONResponse(_out(b))


@router.delete("/api/base-blocks/{block_id}")
def delete_block(block_id: str, user: User = Depends(resolve_user)):
    with Session(engine) as db:
        db.delete(_get(db, user, block_id))
        db.commit()
        return JSONResponse({"deleted": True})


@router.get("/api/base-blocks/{block_id}/targets")
def block_targets(block_id: str, user: User = Depends(resolve_user)):
    with Session(engine) as db:
        b = _get(db, user, block_id)
        settings = settings_from_row(db.get(RevampLoadSettings, user.id))
        weeks = bt.compute_block_targets(db, user.id, b, settings=settings)
        return JSONResponse({"block": _out(b), "weeks": [weeks[k] for k in sorted(weeks)]})


@router.get("/api/base-blocks/suggestion")
def suggestion(user: User = Depends(resolve_user)):
    """The next unconfirmed block after the user's most recent past-or-upcoming A race."""
    with Session(engine) as db:
        settings = settings_from_row(db.get(RevampLoadSettings, user.id))
        races = (
            db.query(Race)
            .filter(Race.user_id == user.id, Race.priority == "A", Race.status != "abandoned", Race.race_type == "race")
            .order_by(Race.race_date)
            .all()
        )
        blocks = bt.blocks_for_user(db, user.id)
        today = today_bangkok()
        for i, r in enumerate(races):
            if r.race_date + timedelta(days=60) < today:
                continue
            if any(b.after_race_id == r.id for b in blocks):
                continue
            nxt = races[i + 1] if i + 1 < len(races) else None
            s = bt.suggest_block_after_race(r, nxt, recovery_days=recovery_days_for(r, settings))
            if s and not any(b.start_date <= date.fromisoformat(s["end_date"]) and b.end_date >= date.fromisoformat(s["start_date"]) for b in blocks):
                return JSONResponse({"suggestion": s})
        return JSONResponse({"suggestion": None})
