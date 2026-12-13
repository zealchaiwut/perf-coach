"""#2086: 60 s per-user cache for the Home payload.

#2092: a durable Home snapshot sits behind it (``summary_cache`` row, written
by the worker precompute and by the first live compute). A cold web process
serves the snapshot with one SELECT instead of ~75 queries on remote Neon.
Any plan/sync/body-log write drops the snapshots; ``SNAPSHOT_MAX_AGE`` bounds
staleness for writes the web process never sees (e.g. the compute worker).

Invalidated when the user changes the plan or a sync finishes (see the
mutation hook in ``backend.main``). The TTL bounds staleness for writes made
by another process (e.g. the compute worker).
"""
from __future__ import annotations

import copy
import threading
import time
import uuid
from typing import Any, Callable

TTL_SECONDS = 60.0
SNAPSHOT_KEY = "derived:home:v2"  # #2141: v4 sectioned payload
SNAPSHOT_KEY_FAST = "derived:home:v2:fast"  # #2170: first-paint part
SNAPSHOT_KEY_SLOW = "derived:home:v2:slow"  # #2170: radar / load / trends / anchors / results part
PART_KEYS = {"fast": SNAPSHOT_KEY_FAST, "slow": SNAPSHOT_KEY_SLOW}
LEGACY_SNAPSHOT_KEY = "derived:home:v1"  # retired v3 key; kept only so snapshot_drop clears old rows
SNAPSHOT_MAX_AGE = 600.0  # seconds
_lock = threading.Lock()
_store: dict[tuple[uuid.UUID, str], tuple[float, dict[str, Any]]] = {}


def get_or_compute(user_id: uuid.UUID, day_key: str, compute: Callable[[], dict[str, Any]],
                   *, now: Callable[[], float] = time.monotonic) -> dict[str, Any]:
    key = (user_id, day_key)
    with _lock:
        hit = _store.get(key)
        if hit and now() - hit[0] < TTL_SECONDS:
            return copy.deepcopy(hit[1])
    payload = compute()
    with _lock:
        _store[key] = (now(), copy.deepcopy(payload))
    return payload


def _read_row(user_id: uuid.UUID, key: str | None = None):
    from sqlalchemy.orm import Session

    from backend.db import engine
    from backend.models import SummaryCache

    with Session(engine) as s:
        return (
            s.query(SummaryCache.signature, SummaryCache.payload)
            .filter(SummaryCache.user_id == user_id, SummaryCache.cache_key == (key or SNAPSHOT_KEY))
            .first()
        )


def snapshot_read(user_id: uuid.UUID, day_key: str, *, now: Callable[[], float] = time.time, key: str | None = None) -> dict[str, Any] | None:
    """Fresh Home snapshot for ``user_id`` and ``day_key``, else ``None``."""
    try:
        row = _read_row(user_id) if key is None else _read_row(user_id, key)
    except Exception:
        from backend.utils.log import get_logger

        get_logger(__name__).exception("home snapshot read failed for %s", user_id)
        return None
    if row is None or row[0] != _snapshot_sig(day_key) or not isinstance(row[1], dict):
        return None
    taken, payload = row[1].get("snapshot_at"), row[1].get("payload")
    if not isinstance(taken, (int, float)) or not isinstance(payload, dict):
        return None
    if now() - taken > SNAPSHOT_MAX_AGE:
        return None
    return payload


def snapshot_write(user_id: uuid.UUID, day_key: str, payload: dict[str, Any], *, now: Callable[[], float] = time.time, key: str | None = None) -> None:
    from backend.services import summary_cache_store as store

    key = key or SNAPSHOT_KEY
    store.summary_cache_put(user_id, key, _snapshot_sig(day_key), {"snapshot_at": now(), "payload": payload})
    store._SUMMARY_CACHE.pop((str(user_id), key), None)  # reads go to the DB row


def snapshot_drop(user_id: uuid.UUID | None = None) -> None:
    """Delete stored snapshots (one user, or all). Best effort."""
    from sqlalchemy.orm import Session

    from backend.db import engine
    from backend.models import SummaryCache
    from backend.utils.log import get_logger

    try:
        with Session(engine) as s:
            q = s.query(SummaryCache).filter(SummaryCache.cache_key.in_((SNAPSHOT_KEY, SNAPSHOT_KEY_FAST, SNAPSHOT_KEY_SLOW, LEGACY_SNAPSHOT_KEY)))
            if user_id is not None:
                q = q.filter(SummaryCache.user_id == user_id)
            q.delete(synchronize_session=False)
            s.commit()
    except Exception:
        get_logger(__name__).exception("home snapshot drop failed")


def _snapshot_sig(day_key: str) -> str:
    return f"home|{day_key}"


def get_or_snapshot(user_id: uuid.UUID, day_key: str, compute: Callable[[], dict[str, Any]], *, key: str | None = None) -> dict[str, Any]:
    """In-process cache, then durable snapshot, then a live compute that refreshes both."""
    def _from_snapshot_or_live() -> dict[str, Any]:
        kw = {} if key is None else {"key": key}
        snap = snapshot_read(user_id, day_key, **kw)
        if snap is not None:
            return snap
        payload = compute()
        snapshot_write(user_id, day_key, payload, **kw)
        return payload

    mem_key = f"{key or SNAPSHOT_KEY}|{day_key}"
    return get_or_compute(user_id, mem_key, _from_snapshot_or_live)


def invalidate(user_id: uuid.UUID | None = None) -> None:
    with _lock:
        if user_id is None:
            _store.clear()
            return
        for k in [k for k in _store if k[0] == user_id]:
            del _store[k]


INVALIDATING_PREFIXES = (
    "/api/plan", "/api/strava", "/api/stryd", "/api/sync", "/api/races",
    "/api/body-log", "/api/workouts", "/api/coach",
    # #2141: every other write that changes a Home value
    "/api/planned-sessions",      # create / edit / move / keep / match / delete
    "/api/week-draft",
    "/api/weight-entries", "/api/weight-targets",
    "/api/daily-metrics",         # daily basics
    "/api/weekly-check-in",
    "/api/performance/anchor-lifts",
    "/api/strength-sessions",
)


def should_invalidate(method: str, path: str) -> bool:
    return method.upper() in ("POST", "PUT", "PATCH", "DELETE") and path.startswith(INVALIDATING_PREFIXES)


def user_id_from_cookie(token: str | None) -> uuid.UUID | None:
    """User id in a valid signed session cookie, else ``None`` (caller clears all)."""
    if not token:
        return None
    try:
        from backend.auth import read_session_cookie

        return uuid.UUID(str(read_session_cookie(token)["user_id"]))
    except Exception:
        return None
