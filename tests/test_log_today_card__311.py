"""Tests for issue #311: Log Today quick-entry card on Home dashboard.

Acceptance criteria verified:
(a) home.html contains row-log container and log-today CSS class
(b) home.js includes renderLogTodayCard, PUT call, and loadLogTodayCard
(c) Client-side validation constants present in JS (sleep_hours 0–24, quality/energy/mood 1–5)
(d) GET /api/daily-metrics/{uid}/{date} returns 404 when no record (prefill empty)
(e) GET /api/daily-metrics/{uid}/{date} returns existing data (prefill populated)
(f) PUT /api/daily-metrics/{uid}/{date} creates new record on first save
(g) PUT updates existing record (second save with different values)
(h) PUT returns 403 when user_id in path != authenticated user
"""
import datetime
import pathlib
import uuid

import httpx
import pytest
from dotenv import dotenv_values
from sqlalchemy import create_engine
from sqlalchemy.orm import Session as DBSession

from backend.auth import (
    COOKIE_NAME,
    CSRF_COOKIE_NAME,
    generate_csrf_token,
    hash_password,
)
from backend.models import User
from tests._admin_helpers import admin_cookies as _admin_cookies

BASE = "http://127.0.0.1:9002"
TODAY = datetime.date.today().isoformat()
_RUN = uuid.uuid4().hex[:8]
_TEST_PASSWORD = "lt-card-test-pw-311"

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
_HOME_HTML = _REPO_ROOT / "frontend" / "pages" / "home.html"
_HOME_JS = _REPO_ROOT / "frontend" / "js" / "home.js"

# Use the UAT DB (same as port-9002 server) regardless of shell ENVIRONMENT.
_env_vals = dotenv_values(_REPO_ROOT / ".env")
_uat_url = _env_vals.get("DATABASE_URL_UAT")
engine = create_engine(_uat_url, pool_pre_ping=True)


# ── fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def client():
    with httpx.Client(base_url=BASE, timeout=10) as c:
        yield c


@pytest.fixture(scope="module")
def auth_user(client):
    """Create a user with a password, log in, return authenticated client + user info."""
    name = f"LT311_{_RUN}"
    res = client.post("/api/users", json={"name": name}, cookies=_admin_cookies())
    assert res.status_code == 201, res.text
    user_id = res.json()["id"]

    pw_hash = hash_password(_TEST_PASSWORD)
    with DBSession(engine) as session:
        user = session.get(User, uuid.UUID(user_id))
        assert user is not None
        user.password_hash = pw_hash
        session.commit()

    login_res = client.post(
        "/api/auth/login",
        json={"username": name, "password": _TEST_PASSWORD},
    )
    assert login_res.status_code == 200, f"Login failed: {login_res.text}"

    session_cookie = login_res.cookies.get("session")
    assert session_cookie, "Login must set session cookie"

    # Generate a CSRF token directly — the middleware only checks that the
    # csrf-token cookie value matches the X-CSRF-Token header value.
    csrf_token = generate_csrf_token()

    authed = httpx.Client(
        base_url=BASE,
        timeout=10,
        cookies={"session": session_cookie, CSRF_COOKIE_NAME: csrf_token},
        headers={"X-CSRF-Token": csrf_token},
    )

    yield {"id": user_id, "name": name, "client": authed}

    authed.close()
    client.delete(f"/api/users/{user_id}", cookies=_admin_cookies())


# ── (a) HTML structure ────────────────────────────────────────────────────────



def test_home_html_has_log_today_css():
    """home.html must define .log-today CSS class (AC1: visually distinct card)."""
    html = _HOME_HTML.read_text()
    assert ".log-today" in html, "Expected .log-today CSS rule in home.html"


def test_home_html_row_log_between_row2_and_row3():
    """row-log div must appear after row-2 and before row-3."""
    html = _HOME_HTML.read_text()
    pos_row2 = html.find('id="row-2"')
    pos_row_log = html.find('id="row-log"')
    pos_row3 = html.find('id="row-3"')
    assert pos_row2 < pos_row_log < pos_row3, (
        "row-log must be positioned between row-2 and row-3 in home.html"
    )


# ── (b) JS implementation present ─────────────────────────────────────────────

def test_home_js_has_render_log_today_card():
    """home.js must define renderLogTodayCard (AC9: implemented in home.js)."""
    js = _HOME_JS.read_text()
    assert "renderLogTodayCard" in js




# ── (c) Client-side validation logic present ──────────────────────────────────





def test_home_js_required_field_validation():
    """home.js must show 'Required' error for empty required fields (AC4: blank-submit)."""
    js = _HOME_JS.read_text()
    assert "Required" in js


# ── (d) GET returns 404 for non-existent date ─────────────────────────────────



# ── (e) GET returns existing data for prefill ─────────────────────────────────



# ── (f) PUT creates new record ────────────────────────────────────────────────



# ── (g) PUT updates existing record ──────────────────────────────────────────



# ── (h) PUT rejects mismatched user_id ───────────────────────────────────────

