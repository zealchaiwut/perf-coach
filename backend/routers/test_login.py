"""UAT-only test login (#2067).

``POST /auth/test-login`` lets an unattended client (Lookout screenshot
capture) obtain a normal session for the seeded test athlete without Google.

The router is registered ONLY when ``APP_ENV=uat`` (see ``include_if_uat``).
In every other environment the route does not exist: it 404s and is absent
from the OpenAPI schema.
"""
import hmac
import logging
import os
import time
from typing import Optional

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from backend.auth import get_client_ip, set_session

_log = logging.getLogger(__name__)

# Name of the dedicated seeded test athlete (created by the UAT seed script).
# The route only ever logs in this user.
TEST_ATHLETE_NAME = "lookout-test"

_MAX_FAILURES = 5
_WINDOW_SECONDS = 300
_failures: dict[str, dict] = {}  # ip -> {"count", "window_start"}

router = APIRouter()


def is_uat() -> bool:
    return os.getenv("APP_ENV", "").strip().lower() == "uat"


def _rate_limited(ip: str) -> bool:
    entry = _failures.get(ip)
    if entry is None:
        return False
    if time.time() - entry["window_start"] > _WINDOW_SECONDS:
        del _failures[ip]
        return False
    return entry["count"] >= _MAX_FAILURES


def _record_failure(ip: str) -> None:
    now = time.time()
    entry = _failures.get(ip)
    if entry is None or now - entry["window_start"] > _WINDOW_SECONDS:
        _failures[ip] = {"count": 1, "window_start": now}
    else:
        entry["count"] += 1


def _bearer(request: Request) -> Optional[str]:
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return None
    return value.strip()


def _find_test_athlete() -> Optional[dict]:
    from backend.db import engine
    from backend.models import User

    with Session(engine) as session:
        user = session.query(User).filter(User.name == TEST_ATHLETE_NAME).first()
        if user is None or not getattr(user, "is_active", True):
            return None
        return {"id": str(user.id), "name": user.name, "is_admin": bool(user.is_admin)}


@router.post("/auth/test-login")
def test_login(request: Request):
    ip = get_client_ip(request)
    if _rate_limited(ip):
        _log.warning("test-login rate limited ip=%s", ip)
        raise HTTPException(status_code=429, detail="Too many failed attempts")

    expected = os.getenv("LOOKOUT_UAT_TOKEN", "")
    presented = _bearer(request)
    if presented is None:
        _log.warning("test-login attempt without token ip=%s", ip)
        _record_failure(ip)
        raise HTTPException(status_code=401, detail="Invalid token")
    # Unset/empty server token never authenticates.
    if not expected or not hmac.compare_digest(presented.encode(), expected.encode()):
        _log.warning("test-login bad token ip=%s", ip)
        _record_failure(ip)
        raise HTTPException(status_code=401, detail="Invalid token")

    athlete = _find_test_athlete()
    if athlete is None:
        raise HTTPException(status_code=503, detail="Test athlete not seeded")
    _failures.pop(ip, None)
    resp = JSONResponse(athlete)
    set_session(resp, athlete["id"])
    return resp


def include_if_uat(app: FastAPI) -> bool:
    """Register the router on ``app`` only when APP_ENV=uat. Returns True if registered."""
    if is_uat():
        app.include_router(router)
        return True
    return False
