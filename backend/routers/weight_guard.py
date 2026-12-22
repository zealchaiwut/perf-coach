"""V-4 Plan settings > Weight: on/off, goal weight, bands. Numbers owned by services/weight_guard.py."""
from __future__ import annotations

from datetime import timedelta
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.auth import resolve_user
from backend.db import engine
from backend.models import User, UserPreferences, WeightTarget
from backend.services import weight_guard as wg
from backend.services import weight_stats as ws_mod
from backend.utils.time import today_bangkok

router = APIRouter()


class _In(BaseModel):
    enabled: Optional[bool] = None
    sleep: Optional[bool] = None
    goal_weight_kg: Optional[float] = None
    clear_goal: Optional[bool] = None
    bands: Optional[dict[str, list[float]]] = None


def _out(db, user_id) -> dict[str, Any]:
    cfg = wg.settings(db, user_id)
    goal = db.query(WeightTarget).filter(WeightTarget.user_id == user_id, WeightTarget.status == "active").first()
    return {"enabled": cfg["enabled"], "sleep": cfg["sleep"], "bands": cfg["bands"], "defaults": {k: list(v) for k, v in wg.DEFAULT_BANDS.items()},
            "goal_weight_kg": float(goal.target_weight_kg) if goal is not None else None}


@router.get("/api/weight-guard/settings")
def get_settings(user: User = Depends(resolve_user)):
    with Session(engine) as db:
        return JSONResponse(_out(db, user.id))


@router.put("/api/weight-guard/settings")
def put_settings(body: _In, user: User = Depends(resolve_user)):
    today = today_bangkok()
    with Session(engine) as db:
        p = db.query(UserPreferences).filter(UserPreferences.user_id == user.id).first()
        if p is None:
            p = UserPreferences(user_id=user.id)
            db.add(p)
        if body.enabled is not None:
            p.weight_guard_enabled = body.enabled
        if body.sleep is not None:
            p.weight_guard_sleep = body.sleep
        if body.bands is not None:
            merged = dict(p.weight_guard_bands or {})
            for k, v in body.bands.items():
                if k not in ("base", "build"):
                    raise HTTPException(status_code=422, detail={"field": f"bands.{k}", "error": "unknown band"})
                if len(v) != 2 or not (0 <= v[0] <= v[1] <= 3):
                    raise HTTPException(status_code=422, detail={"field": f"bands.{k}", "error": "need 0 <= low <= high <= 3 (% of body weight per week)"})
                merged[k] = [float(v[0]), float(v[1])]
            p.weight_guard_bands = merged
        goal = db.query(WeightTarget).filter(WeightTarget.user_id == user.id, WeightTarget.status == "active").first()
        if body.clear_goal and goal is not None:
            goal.status = "abandoned"
        elif body.goal_weight_kg is not None:
            if not (30 <= body.goal_weight_kg <= 300):
                raise HTTPException(status_code=422, detail={"field": "goal_weight_kg", "error": "30–300"})
            if goal is not None:
                goal.target_weight_kg = body.goal_weight_kg
            else:
                entries = ws_mod._load_weight_entries(db, user.id, today)
                if not entries:
                    raise HTTPException(status_code=422, detail={"field": "goal_weight_kg", "error": "log a weigh-in first"})
                db.add(WeightTarget(user_id=user.id, start_weight_kg=entries[-1]["weight_kg"], start_date=today,
                                    target_weight_kg=body.goal_weight_kg, target_date=today + timedelta(days=365)))
        db.commit()
        return JSONResponse(_out(db, user.id))
