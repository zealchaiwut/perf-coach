"""#2354: review list for runs saved twice. Nothing merges without the user.

GET  /api/duplicates                 likely + possible pairs, plus recent merges that can be undone
POST /api/duplicates/merge           {a_id, b_id}  -> merge, rebuild snapshots/caches
POST /api/duplicates/keep-both       {a_id, b_id}  -> remembered, pair is not suggested again
POST /api/duplicates/undo            {merge_id}    -> exact original rows and totals come back
"""
from __future__ import annotations

import uuid as _uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.auth import resolve_user
from backend.db import engine
from backend.models import User
from backend.services import dedupe

router = APIRouter()


class PairBody(BaseModel):
    a_id: str
    b_id: str


class UndoBody(BaseModel):
    merge_id: str


def _uuid_or_400(v: str) -> _uuid.UUID:
    try:
        return _uuid.UUID(v)
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(status_code=400, detail="invalid id")


@router.get("/api/duplicates")
def list_duplicates(user: User = Depends(resolve_user)):
    with Session(engine) as s:
        found = dedupe.find_duplicates(s, user.id)
        return JSONResponse({**found, "merges": dedupe.list_merges(s, user.id)})


@router.post("/api/duplicates/merge")
def merge_duplicates(body: PairBody, user: User = Depends(resolve_user)):
    a, b = _uuid_or_400(body.a_id), _uuid_or_400(body.b_id)
    with Session(engine) as s:
        try:
            m = dedupe.merge_workouts(s, user.id, a, b)
        except LookupError:
            raise HTTPException(status_code=404, detail="run not found")
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e))
        s.commit()
        merge_id = str(m.id)
    dedupe.rebuild_after_change(user.id)
    return JSONResponse({"merge_id": merge_id})


@router.post("/api/duplicates/keep-both")
def keep_both(body: PairBody, user: User = Depends(resolve_user)):
    a, b = _uuid_or_400(body.a_id), _uuid_or_400(body.b_id)
    with Session(engine) as s:
        from backend.models import Workout

        n = s.query(Workout).filter(Workout.user_id == user.id, Workout.id.in_([a, b])).count()
        if n != 2:
            raise HTTPException(status_code=404, detail="run not found")
        dedupe.keep_both(s, user.id, a, b)
        s.commit()
    return JSONResponse({"ok": True})


@router.post("/api/duplicates/undo")
def undo(body: UndoBody, user: User = Depends(resolve_user)):
    mid = _uuid_or_400(body.merge_id)
    with Session(engine) as s:
        try:
            dedupe.undo_merge(s, user.id, mid)
        except LookupError:
            raise HTTPException(status_code=404, detail="merge not found")
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e))
        s.commit()
    dedupe.rebuild_after_change(user.id)
    return JSONResponse({"ok": True})
