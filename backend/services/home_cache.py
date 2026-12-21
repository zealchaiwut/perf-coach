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
SNAPSHOT_KEY_PERF_PREFIX = "derived:perf_page:"  # #2215: Performance page snapshots (one per sections|size)
SNAPSHOT_KEY_SEASON = "derived:season:overview"  # #2215: Season overview snapshot
MOBILE_SNAPSHOT_PREFIX = "derived:mobile"  # phone bundle and its slow sections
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
            q = s.query(SummaryCache).filter(
                SummaryCache.cache_key.in_((SNAPSHOT_KEY, SNAPSHOT_KEY_FAST, SNAPSHOT_KEY_SLOW, LEGACY_SNAPSHOT_KEY, SNAPSHOT_KEY_SEASON))
                | SummaryCache.cache_key.like(SNAPSHOT_KEY_PERF_PREFIX + "%")
                | SummaryCache.cache_key.like(MOBILE_SNAPSHOT_PREFIX + "%")
            )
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


# #2179: stale-while-revalidate. A snapshot younger than SNAPSHOT_MAX_AGE is served at once;
# once it is older than REFRESH_AFTER one background refresh (single-flight per user+part) rewrites it.
REFRESH_AFTER = 30.0
_swr_mem: dict[tuple[uuid.UUID, str], tuple[float, dict[str, Any]]] = {}  # (snapshot_at, payload)
_inflight: set[tuple[uuid.UUID, str]] = set()
_generation: dict[Any, int] = {}  # bumped by invalidate(); a refresh started before it is discarded


def _gen(user_id: uuid.UUID) -> int:
    return _generation.get(user_id, 0) + _generation.get(None, 0)


def snapshot_read_aged(user_id: uuid.UUID, day_key: str, key: str, *, now: Callable[[], float] = time.time):
    """``(payload, snapshot_at)`` for a snapshot younger than SNAPSHOT_MAX_AGE, else ``None``."""
    try:
        row = _read_row(user_id, key)
    except Exception:
        from backend.utils.log import get_logger

        get_logger(__name__).exception("home snapshot read failed for %s", user_id)
        return None
    if row is None or row[0] != _snapshot_sig(day_key) or not isinstance(row[1], dict):
        return None
    taken, payload = row[1].get("snapshot_at"), row[1].get("payload")
    if not isinstance(taken, (int, float)) or not isinstance(payload, dict) or now() - taken > SNAPSHOT_MAX_AGE:
        return None
    return payload, float(taken)


def _refresh(user_id: uuid.UUID, day_key: str, key: str, compute: Callable[[], dict[str, Any]], gen: int,
             now: Callable[[], float]) -> None:
    mk = (user_id, f"{key}|{day_key}")
    try:
        payload = compute()
        with _lock:
            if _gen(user_id) != gen:
                return  # a write landed while computing: this result may predate it
            _swr_mem[mk] = (now(), copy.deepcopy(payload))
        snapshot_write(user_id, day_key, payload, key=key, now=now)
    except Exception:
        from backend.utils.log import get_logger

        get_logger(__name__).exception("home snapshot refresh failed for %s", user_id)
    finally:
        with _lock:
            _inflight.discard(mk)


def _schedule_refresh(user_id, day_key, key, compute, now, *, background: bool = True) -> bool:
    mk = (user_id, f"{key}|{day_key}")
    with _lock:
        if mk in _inflight:
            return False
        _inflight.add(mk)
        gen = _gen(user_id)
    if background:
        threading.Thread(target=_refresh, args=(user_id, day_key, key, compute, gen, now), daemon=True).start()
    else:
        _refresh(user_id, day_key, key, compute, gen, now)
    return True


def get_swr(user_id: uuid.UUID, day_key: str, compute: Callable[[], dict[str, Any]], *, key: str,
            now: Callable[[], float] = time.time, background: bool = True,
            write_async: bool = False) -> tuple[dict[str, Any], float]:
    """``(payload, age_seconds)``. Serves a snapshot younger than 10 min immediately and refreshes it
    in the background once it is older than REFRESH_AFTER; computes live only when none exists."""
    mk = (user_id, f"{key}|{day_key}")
    with _lock:
        hit = _swr_mem.get(mk)
    if hit is not None and now() - hit[0] > SNAPSHOT_MAX_AGE:
        hit = None
    if hit is None:
        aged = snapshot_read_aged(user_id, day_key, key, now=now)
        if aged is not None:
            hit = (aged[1], aged[0])
            with _lock:
                _swr_mem[mk] = (hit[0], copy.deepcopy(hit[1]))
    if hit is not None:
        age = max(0.0, now() - hit[0])
        if age >= REFRESH_AFTER:
            _schedule_refresh(user_id, day_key, key, compute, now, background=background)
        return copy.deepcopy(hit[1]), age
    with _lock:
        gen = _gen(user_id)
    payload = compute()
    with _lock:
        fresh = _gen(user_id) == gen
        if fresh:
            _swr_mem[mk] = (now(), copy.deepcopy(payload))
    if fresh:
        if write_async:  # #2215: keep the persist off the request (no write on a GET, no added latency)
            threading.Thread(target=snapshot_write, args=(user_id, day_key, copy.deepcopy(payload)),
                             kwargs={"key": key, "now": now}, daemon=True).start()
        else:
            snapshot_write(user_id, day_key, payload, key=key, now=now)
    return payload, 0.0


def invalidate(user_id: uuid.UUID | None = None) -> None:
    with _lock:
        _generation[user_id] = _generation.get(user_id, 0) + 1
        if user_id is None:
            _swr_mem.clear()
        else:
            for k in [k for k in _swr_mem if k[0] == user_id]:
                del _swr_mem[k]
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
    # #2215: Performance page / Season overview snapshots drop on their own writes too
    "/api/performance/mobility-tests", "/api/v2/season", "/api/load-plan", "/api/plan-settings",
    "/api/decisions", "/api/weight",
    # S-1 (#2269): athlete profile depends on thresholds and review/check-in writes
    "/api/thresholds", "/api/user-preferences",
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
