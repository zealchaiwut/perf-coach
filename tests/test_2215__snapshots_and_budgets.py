"""#2215: Performance/Season durable snapshots, invalidation hooks, sync/status stored-state only."""
import inspect

from backend.services import home_cache


def test_perf_and_season_snapshot_keys_are_dropped_with_home():
    # snapshot_drop clears the perf prefix and season key (same hook as Home)
    src = inspect.getsource(home_cache.snapshot_drop)
    assert "SNAPSHOT_KEY_SEASON" in src and "SNAPSHOT_KEY_PERF_PREFIX" in src


def test_writes_to_season_and_performance_invalidate():
    for path in ("/api/v2/season/ui", "/api/performance/mobility-tests", "/api/load-plan/apply", "/api/plan-settings"):
        method = "PATCH" if path.endswith("/ui") else "POST"
        assert home_cache.should_invalidate(method, path), path
    assert not home_cache.should_invalidate("GET", "/api/v2/season/overview")


def test_season_overview_served_from_snapshot_without_live_compute(monkeypatch):
    import uuid
    from backend.routers import v3_season
    from backend.services import season_overview

    calls = {"n": 0}
    monkeypatch.setattr(season_overview, "timed_build_overview", lambda *a, **k: calls.__setitem__("n", calls["n"] + 1) or {"x": 1})
    store = {}

    def fake_swr(uid, day, compute, *, key, **kw):
        if key not in store:
            store[key] = compute()
        return store[key], 0.0

    monkeypatch.setattr(home_cache, "get_swr", fake_swr)

    class _S:
        def __enter__(self): return object()
        def __exit__(self, *a): return False

    monkeypatch.setattr(v3_season, "Session", lambda e: _S())
    user = type("U", (), {"id": uuid.uuid4()})()
    for _ in range(3):
        v3_season.get_season_overview(None, user)
    assert calls["n"] == 1  # 2nd/3rd loads are snapshot reads


def test_sync_status_makes_no_provider_http_call():
    from backend.services import sync_provider_status as sps
    src = inspect.getsource(sps.build_providers)
    for banned in ("requests.", "httpx.", "refresh_stryd_session", "strava.refresh"):
        assert banned not in src


def test_home_snapshot_refresher_interval_is_long_default():
    """#2246 supersedes the #2215 "tick faster than max age" contract: Home snapshots refresh on
    change (post-sync precompute) and a stale/missing snapshot is computed on demand, so the
    background sweep defaults to >= 6h to let Neon autosuspend."""
    import os
    from backend import worker_app

    if "HOME_SNAPSHOT_REFRESH_SECONDS" not in os.environ:
        assert worker_app.HOME_SNAPSHOT_REFRESH_SECONDS >= 21600
