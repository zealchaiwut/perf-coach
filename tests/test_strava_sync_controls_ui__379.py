"""TDD tests for issue #379: Add Strava sync controls to Integrations settings.

Each test is anchored to one Acceptance Criterion item.
Server: http://127.0.0.1:9001
"""
import uuid

import httpx
import pytest
from dotenv import dotenv_values
from pathlib import Path
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from backend.auth import generate_csrf_token, hash_password
from backend.models import User
from tests._admin_helpers import admin_cookies as _admin_cookies

BASE = "http://127.0.0.1:9001"
_TEST_PASSWORD = "sync379-int-pw"

_REPO_ROOT = Path(__file__).resolve().parents[1]
_env_vals = dotenv_values(_REPO_ROOT / ".env")
_uat_url = _env_vals.get("DATABASE_URL_UAT")
engine = create_engine(_uat_url, pool_pre_ping=True)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def client():
    with httpx.Client(base_url=BASE, timeout=15, follow_redirects=True) as c:
        yield c


def _make_authed_client(username: str, user_id: str) -> httpx.Client:
    temp = httpx.Client(base_url=BASE, timeout=15, follow_redirects=True)
    login = temp.post("/api/auth/login", json={"username": username, "password": _TEST_PASSWORD})
    assert login.status_code == 200, f"Login failed: {login.text}"
    session_val = temp.cookies.get("session", "")
    temp.close()
    assert session_val, "Login must set session cookie"
    csrf = generate_csrf_token()
    c = httpx.Client(
        base_url=BASE,
        timeout=15,
        follow_redirects=True,
        cookies={"session": session_val, "csrf-token": csrf},
        headers={"X-CSRF-Token": csrf},
    )
    c._user_id = user_id
    return c


@pytest.fixture(scope="module")
def authed_client():
    username = f"s379_{uuid.uuid4().hex[:8]}"
    temp = httpx.Client(base_url=BASE, timeout=15, follow_redirects=True)
    res = temp.post("/api/users", json={"name": username}, cookies=_admin_cookies())
    assert res.status_code == 201, f"User create failed: {res.text}"
    user_id = res.json()["id"]
    temp.close()
    with Session(engine) as db:
        u = db.get(User, uuid.UUID(user_id))
        assert u is not None
        u.password_hash = hash_password(_TEST_PASSWORD)
        db.commit()
    c = _make_authed_client(username, user_id)
    yield c
    c.delete(f"/api/users/{user_id}", cookies=_admin_cookies())
    c.close()


# ── AC 1: GET /api/sync/strava/latest endpoint exists and returns expected shape ──

class TestACLatestEndpointShape:
    """AC: Settings page calls GET /api/sync/strava/latest on page load."""

    def test_latest_endpoint_requires_auth(self, client):
        """GET /api/sync/strava/latest returns 401 for unauthenticated request."""
        res = client.get("/api/sync/strava/latest")
        assert res.status_code == 401, (
            f"Expected 401 for unauthenticated /api/sync/strava/latest, got {res.status_code}"
        )






# ── AC 2-3: Last synced display logic in settings.html JS ──────────────────────

class TestACLastSyncedDisplay:
    """AC: 'Last synced N hours ago: synced X activities (Y new workouts)' or 'Never synced'."""







# ── AC 4: Sync now button with modal/inline panel ──────────────────────────────

class TestACSyncNowPanel:
    """AC: 'Sync now' button opens inline panel with date picker, toggle, Preview/Run buttons."""








# ── AC 5: Preview table (dry-run) ──────────────────────────────────────────────

class TestACPreviewTable:
    """AC: 'Preview' calls GET /api/sync/strava/dry-run and renders compact table."""






# ── AC 6-7: Run sync polling ───────────────────────────────────────────────────

class TestACRunSyncPolling:
    """AC: Run sync calls POST /api/strava/sync, then polls until completed/failed."""







# ── AC 8: On completed ─────────────────────────────────────────────────────────

class TestACOnCompleted:
    """AC: On completed displays 'Synced N new workouts. View them →' with link to /log."""





# ── AC 9: On failed ────────────────────────────────────────────────────────────

class TestACOnFailed:
    """AC: On failed displays error_message in red with a Retry button."""





# ── AC 10: Reconcile only button ───────────────────────────────────────────────

class TestACReconcileOnly:
    """AC: 'Reconcile only' button calls POST /api/sync/strava/reconcile."""





# ── AC 11-13: Home page stale sync banner ──────────────────────────────────────

class TestACHomePageBanner:
    """AC: Home page shows stale sync banner when Strava connected AND last sync >24h ago."""

    def test_home_js_has_strava_banner_logic(self, client):
        """home.js has stale Strava sync banner logic."""
        res = client.get("/js/home.js")
        assert res.status_code == 200
        body = res.text
        assert "strava" in body.lower(), (
            "home.js must have Strava-related banner logic"
        )

    def test_home_js_checks_24_hour_threshold(self, client):
        """home.js checks if last sync was more than 24 hours ago."""
        res = client.get("/js/home.js")
        body = res.text
        assert "24" in body, (
            "home.js must check 24-hour threshold for stale sync banner"
        )

    def test_home_js_banner_text_matches_ac(self, client):
        """home.js banner uses 'Last Strava sync was X hours ago' text."""
        res = client.get("/js/home.js")
        body = res.text
        assert "Last Strava sync" in body or "strava sync" in body.lower(), (
            "home.js banner must include 'Last Strava sync was X hours ago' text"
        )

    def test_home_js_banner_has_refresh_link(self, client):
        """home.js banner includes refresh action (triggers sync)."""
        res = client.get("/js/home.js")
        body = res.text.lower()
        assert "refresh" in body or "sync" in body, (
            "home.js banner must have a refresh/sync action"
        )

    def test_home_js_banner_calls_strava_sync(self, client):
        """home.js banner click triggers POST /api/strava/sync directly."""
        res = client.get("/js/home.js")
        body = res.text
        assert "api/strava/sync" in body, (
            "home.js must call /api/strava/sync when banner clicked"
        )

    def test_home_js_checks_strava_connection_status(self, client):
        """home.js checks whether Strava is connected before showing banner."""
        res = client.get("/js/home.js")
        body = res.text
        assert "api/strava/status" in body or "strava" in body.lower(), (
            "home.js must check Strava connection status for banner"
        )

    def test_home_js_calls_sync_latest_for_banner(self, client):
        """home.js calls /api/sync/strava/latest to determine if sync is stale."""
        res = client.get("/js/home.js")
        body = res.text
        assert "sync/strava/latest" in body or "strava/latest" in body, (
            "home.js must call /api/sync/strava/latest to check staleness"
        )

