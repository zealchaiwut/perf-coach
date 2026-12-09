"""#2086: 60 s per-user cache for the Home payload.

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
)


def should_invalidate(method: str, path: str) -> bool:
    return method.upper() in ("POST", "PUT", "PATCH", "DELETE") and path.startswith(INVALIDATING_PREFIXES)
