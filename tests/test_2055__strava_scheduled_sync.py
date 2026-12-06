"""#2055 — Strava token refresh, 2-hourly schedule, on-open catch-up, reauth state. No live HTTP."""
import urllib.error
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.services import strava as strava_svc
from backend.services.sync_provider_status import (
    annotate_provider,
    strava_catchup_needed,
    _needs_reauth,
)

NOW = datetime(2026, 12, 6, 12, 0, 0, tzinfo=timezone.utc)


# --- AC: token refreshed automatically before expiry, expiry moves forward ---
def test_refresh_moves_expiry_forward(monkeypatch):
    row = NS(
        user_id="u", expires_at=datetime.now(timezone.utc) + timedelta(seconds=60),
        access_token_encrypted="a", refresh_token_encrypted="r", updated_at=None,
    )
    new_exp = int((datetime.now(timezone.utc) + timedelta(hours=6)).timestamp())

    class Q:
        def filter(self, *a): return self
        def one_or_none(self): return row

    class S:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def query(self, *a): return Q()
        def commit(self): pass

    monkeypatch.setattr(strava_svc, "Session", lambda e: S())
    monkeypatch.setattr(strava_svc, "_decrypt", lambda v: "dec")
    monkeypatch.setattr(strava_svc, "_encrypt", lambda v: "enc:" + v)
    before = row.expires_at
    with patch.object(strava_svc, "_call_strava_refresh",
                      return_value={"access_token": "A2", "refresh_token": "R2", "expires_at": new_exp}):
        assert strava_svc.refresh_token_if_needed("u") == "dec"
    assert row.expires_at > before + timedelta(hours=5)


# --- AC: simulated refresh failure -> reauth -> Reconnect ---
def test_revoked_refresh_raises_reauth(monkeypatch):
    row = NS(user_id="u", expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
             access_token_encrypted="a", refresh_token_encrypted="r", updated_at=None)

    class Q:
        def filter(self, *a): return self
        def one_or_none(self): return row

    class S:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def query(self, *a): return Q()

    monkeypatch.setattr(strava_svc, "Session", lambda e: S())
    monkeypatch.setattr(strava_svc, "_decrypt", lambda v: "dec")
    err = urllib.error.HTTPError("u", 400, "Bad Request", {}, None)
    with patch.object(strava_svc, "_call_strava_refresh", side_effect=err):
        with pytest.raises(strava_svc.StravaReauthRequired):
            strava_svc.refresh_token_if_needed("u")


def test_reauth_error_shows_reconnect():
    err = str(strava_svc.StravaReauthRequired())
    assert _needs_reauth("strava", err)
    p = annotate_provider({"provider": "strava", "connected": True, "needs_reauth": True, "last_error": err,
                           "last_success_at": None})
    assert p["ui_action"] == "reauth"
    assert p["ui_label"] == "Reconnect"


def test_stryd_reauth_label_unchanged():
    p = annotate_provider({"connected": True, "needs_reauth": True, "last_success_at": None})
    assert p["ui_label"] == "Sign in again"


def test_transient_refresh_error_is_not_reauth():
    err = urllib.error.HTTPError("u", 503, "x", {}, None)
    assert not strava_svc.is_revoked_error(err)
    assert strava_svc.is_revoked_error(urllib.error.HTTPError("u", 401, "x", {}, None))


# --- AC: catch-up on open when last sync > 6h ---
def test_catchup_threshold():
    assert strava_catchup_needed(NOW - timedelta(hours=6, minutes=1), now=NOW)
    assert not strava_catchup_needed(NOW - timedelta(hours=5, minutes=59), now=NOW)
    assert strava_catchup_needed(None, now=NOW)


def test_catchup_endpoint_requires_auth():
    assert TestClient(app).post("/api/strava/sync-if-stale").status_code == 401


# --- AC: scheduled every 2h ---
def test_scheduler_interval_is_two_hours():
    from backend import worker_app
    assert worker_app.STRAVA_SYNC_INTERVAL_SECONDS == 7200


def test_interval_tick_enqueues_strava_only_with_bucketed_dedupe():
    from backend import worker_app
    calls = []
    with patch.object(worker_app, "_users_with_strava_tokens", return_value=["u1"]), \
         patch.object(worker_app.job_queue, "enqueue", side_effect=lambda *a, **k: calls.append((a, k))):
        n = worker_app._enqueue_strava_interval_sync(NOW)
    assert n == 1
    (a, k) = calls[0]
    assert a[0] == "strava_sync" and k["enqueued_by"] == "schedule"
    assert k["dedupe_key"].startswith("strava_sync:u1:")


def test_interval_dedupe_differs_between_buckets():
    from backend import worker_app
    keys = []
    for t in (NOW, NOW + timedelta(hours=2)):
        with patch.object(worker_app, "_users_with_strava_tokens", return_value=["u1"]), \
             patch.object(worker_app.job_queue, "enqueue", side_effect=lambda *a, **k: keys.append(k["dedupe_key"])):
            worker_app._enqueue_strava_interval_sync(t)
    assert keys[0] != keys[1]


def test_catchup_endpoint_starts_when_stale_and_skips_when_fresh(monkeypatch):
    import backend.main as m
    from backend.auth import resolve_user
    user = NS(id=uuid.uuid4())
    app.dependency_overrides[resolve_user] = lambda: user

    class S:
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setattr(m, "Session", lambda e: S())
    started = []
    monkeypatch.setattr(m, "strava_sync", lambda body, u: (started.append(1), NS(status_code=202))[1])
    import backend.services.sync_provider_status as sps
    try:
        c = TestClient(app)
        base = {"connected": True, "needs_reauth": False, "running": False}
        monkeypatch.setattr(sps, "build_providers", lambda s, u: {"strava": {**base, "last_success_at": (datetime.now(timezone.utc) - timedelta(hours=7)).isoformat()}})
        assert c.post("/api/strava/sync-if-stale").json()["started"] is True
        monkeypatch.setattr(sps, "build_providers", lambda s, u: {"strava": {**base, "last_success_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()}})
        assert c.post("/api/strava/sync-if-stale").json()["started"] is False
        monkeypatch.setattr(sps, "build_providers", lambda s, u: {"strava": {**base, "needs_reauth": True, "last_success_at": None}})
        assert c.post("/api/strava/sync-if-stale").json()["started"] is False
    finally:
        app.dependency_overrides.clear()
    assert len(started) == 1
