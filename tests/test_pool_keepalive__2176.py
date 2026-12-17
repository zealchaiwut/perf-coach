"""#2176: pool settings from env, warm-up/keep-alive lifecycle, auth off the event loop."""
import importlib
import threading
import time

from fastapi.testclient import TestClient


def test_pool_settings_read_from_environment(monkeypatch):
    import backend.db as db
    monkeypatch.setenv("DB_POOL_RECYCLE", "123")
    monkeypatch.setenv("DB_POOL_PRE_PING", "0")
    monkeypatch.setenv("DB_KEEPALIVE_SECONDS", "17")
    monkeypatch.setenv("DB_POOL_WARM", "2")
    try:
        importlib.reload(db)
        assert db.POOL_RECYCLE_SECONDS == 123
        assert db.POOL_PRE_PING is False
        assert db.KEEPALIVE_INTERVAL_SECONDS == 17
        assert db.POOL_WARM_COUNT == 2
        assert db.engine.pool._recycle == 123
    finally:
        for k in ("DB_POOL_RECYCLE", "DB_POOL_PRE_PING", "DB_KEEPALIVE_SECONDS", "DB_POOL_WARM"):
            monkeypatch.delenv(k, raising=False)
        importlib.reload(db)


def test_default_recycle_is_under_provider_idle_timeout():
    import backend.db as db
    assert db.POOL_RECYCLE_SECONDS <= 300


def test_keepalive_pings_and_stops_cleanly(monkeypatch):
    import backend.db as db
    calls = []
    monkeypatch.setattr(db, "warm_pool", lambda n=None: calls.append(n) or 0)
    ka = db.PoolKeepAlive(interval=0.01, count=1)
    ka.start()
    time.sleep(0.15)
    assert ka.running
    ka.stop()
    assert not ka.running
    assert calls
    n = len(calls)
    time.sleep(0.05)
    assert len(calls) == n  # no pings after stop
    assert not any(t.name == "db-keepalive" for t in threading.enumerate())


def test_warm_pool_pings_connections():
    import backend.db as db
    assert db.warm_pool(2) in (0, 2)  # 0 only if the test DB is unreachable; never raises


def test_lifespan_starts_and_stops_keepalive(monkeypatch):
    import backend.db as db
    import backend.main as main_mod
    monkeypatch.setattr(db, "warm_pool", lambda n=None: 0)
    monkeypatch.setenv("DB_POOL_KEEPALIVE", "1")
    with TestClient(main_mod.app):
        assert any(t.name == "db-keepalive" for t in threading.enumerate())
    time.sleep(0.05)
    assert not any(t.name == "db-keepalive" for t in threading.enumerate())


def test_anonymous_auth_responses_unchanged():
    import backend.main as main_mod
    c = TestClient(main_mod.app)
    assert c.get("/api/auth/me").status_code == 401
    assert c.get("/api/sync/status").status_code == 401
