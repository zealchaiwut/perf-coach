"""Admin API + page for the AI refinement log, metrics and kill switch (#2289 U-5)."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.auth import ADMIN_COOKIE_NAME, get_admin_secret, read_admin_cookie, require_admin
from backend.db import engine
from backend.services import ai_refinement_metrics as m

_root = Path(__file__).parent.parent.parent
router = APIRouter()


class KillSwitchIn(BaseModel):
    enabled: bool


@router.get("/admin/ai-refinement", include_in_schema=False)
def ai_refinement_page(request: Request):
    if not get_admin_secret():
        raise HTTPException(status_code=403, detail="Admin access is disabled on this instance")
    token = request.cookies.get(ADMIN_COOKIE_NAME)
    if token:
        try:
            read_admin_cookie(token)
            return FileResponse(str(_root / "frontend" / "pages" / "admin-ai-refinement.html"))
        except ValueError:
            pass
    return FileResponse(str(_root / "frontend" / "pages" / "admin-login.html"))


@router.get("/api/admin/ai-refinement", dependencies=[Depends(require_admin)])
def ai_refinement_overview(limit: int = 100):
    with Session(engine) as db:
        return JSONResponse({"enabled": m.refinement_globally_enabled(),
                             "jobs": m.job_log(db, limit=max(1, min(limit, 500))),
                             "metrics": m.metrics(db)})


@router.post("/api/admin/ai-refinement/kill-switch", dependencies=[Depends(require_admin)])
def ai_refinement_kill_switch(body: KillSwitchIn):
    m.set_globally_enabled(body.enabled)
    return JSONResponse({"enabled": m.refinement_globally_enabled()})
