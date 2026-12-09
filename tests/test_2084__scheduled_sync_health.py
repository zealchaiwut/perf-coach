"""#2084 — scheduled-sync health line, 6h Home alert, start-all launcher. No live HTTP."""
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS

from fastapi.testclient import TestClient

from backend.main import app
from backend.services.sync_provider_status import scheduled_sync_health

NOW = datetime(2026, 12, 9, 12, 30, tzinfo=timezone.utc)
ROOT = Path(__file__).resolve().parent.parent


def _run(status, minutes_ago, error=None):
    return NS(status=status, error=error, started_at=NOW - timedelta(minutes=minutes_ago),
              finished_at=NOW - timedelta(minutes=minutes_ago))


def test_health_ok():
    h = scheduled_sync_health(_run("success", 30), now=NOW)
    assert h["state"] == "ok" and h["stale"] is False
    assert h["line"].startswith("Scheduled sync · last run ") and h["line"].endswith("· ok")


def test_health_failed_shows_reason():
    h = scheduled_sync_health(_run("error", 30, "Reconnect Strava"), now=NOW)
    assert h["state"] == "failed" and h["line"].endswith("· failed: Reconnect Strava")


def test_health_older_than_6h_is_stale():
    assert scheduled_sync_health(_run("success", 7 * 60), now=NOW)["stale"] is True
    assert scheduled_sync_health(_run("success", 5 * 60), now=NOW)["stale"] is False


def test_health_never_run_is_stale_and_has_no_raw_keys():
    h = scheduled_sync_health(None, now=NOW)
    assert h["stale"] is True and h["state"] == "never"
    assert h["line"] == "Scheduled sync · never run"


def test_health_date_format_is_day_month():
    h = scheduled_sync_health(_run("success", 3 * 24 * 60), now=NOW)
    assert "6 Dec" in h["line"]


def test_endpoint_requires_auth():
    assert TestClient(app).get("/api/sync/scheduled-health").status_code == 401


def test_endpoint_returns_health(monkeypatch):
    import backend.main as m
    from backend.auth import resolve_user
    app.dependency_overrides[resolve_user] = lambda: NS(id=uuid.uuid4())
    monkeypatch.setattr(m, "_scheduled_sync_health_for", lambda uid: scheduled_sync_health(_run("success", 10), now=datetime.now(timezone.utc)))
    try:
        r = TestClient(app).get("/api/sync/scheduled-health")
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 200 and r.json()["state"] == "ok"


def test_frontend_wiring():
    assert "scheduled-health" in (ROOT / "frontend/js/settings-integrations.js").read_text()
    assert "scheduled-health" in (ROOT / "frontend/js/home.js").read_text()
    assert "Coming soon" not in (ROOT / "frontend/pages/settings.html").read_text().split('id="strava-scheduled-sync"')[1][:400]


def test_start_all_launcher_documented():
    sh = ROOT / "scripts/start_all.sh"
    assert sh.exists() and "start_worker.sh" in sh.read_text()
    assert "start_all.sh" in (ROOT / "README.md").read_text()
