"""#2215: query-count ceilings (measured on seeded SQLite via TestClient, no live HTTP).

Ceiling = measured count + 10 percent, rounded up. Measured 17 Dec: sync/status 13 -> 13,
Home fast cold 33 -> 37, Home slow cold 37 -> 41, any snapshot read 1 -> 2.
Performance / Season cold builds do not complete on the SQLite seed (Postgres-only SQL), so their
cold ceilings are owner UAT checks; the warm path is asserted with a stubbed compute.
"""
import sys
import uuid

sys.path.insert(0, "tests")
from test_auth_sync_query_count__2176 import _count, seeded  # noqa: F401,E402

from backend.services import home_cache  # noqa: E402

SYNC_STATUS_MAX = 15
HOME_FAST_COLD_MAX = 37
HOME_SLOW_COLD_MAX = 41
SNAPSHOT_MAX = 2


def test_sync_status_ceiling(seeded):
    client, eng = seeded
    r, st = _count(eng, lambda: client.get("/api/sync/status"))
    assert r.status_code == 200
    assert len(st) <= SYNC_STATUS_MAX, st


def test_home_cold_then_snapshot(seeded):
    client, eng = seeded
    for part, cap in (("fast", HOME_FAST_COLD_MAX), ("slow", HOME_SLOW_COLD_MAX)):
        r, st = _count(eng, lambda: client.get(f"/api/home/revamp?part={part}"))
        assert r.status_code == 200
        assert len(st) <= cap, (part, len(st))
        r, st = _count(eng, lambda: client.get(f"/api/home/revamp?part={part}"))
        assert r.status_code == 200
        assert len(st) <= SNAPSHOT_MAX, (part, st)  # warm = snapshot read, not a rebuild


def test_season_and_performance_warm_is_a_snapshot_read(monkeypatch):
    uid, store, calls = uuid.uuid4(), {}, {"n": 0}

    def compute():
        calls["n"] += 1
        return {"x": 1}

    for key in (home_cache.SNAPSHOT_KEY_SEASON, home_cache.SNAPSHOT_KEY_PERF_PREFIX + "all|10"):
        for _ in range(3):
            home_cache.get_swr(uid, "2026-12-17", compute, key=key, background=False)
    # one compute per key, then served from the (in-process) snapshot
    assert calls["n"] == 2
