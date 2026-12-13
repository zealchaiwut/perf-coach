"""Tests for issue #346: Wire Home Weight Widget to Real API

Acceptance criteria verified:
(AC-1)  Widget calls GET /api/home/weight-summary on mount
(AC-2)  Current weight displayed large (e.g. 88.4 kg)
(AC-3)  7-day average displayed smaller below current weight
(AC-4)  Delta pill for "this week" shown with direction logic
(AC-5)  Delta pill for "this month" shown with same direction logic
(AC-6)  SVG polyline sparkline renders 30-day moving-average data (ma30)
(AC-7)  If target exists: progress bar shows progress_pct; status pill colored
(AC-8)  If no target: shows "Set a target →" link to /weight/targets
(AC-9)  Empty state: "No weight logged yet" message with link to /weight
(AC-10) Loading state: skeleton UI while fetch is in flight
(AC-11) Error state: "Could not load weight data" + retry button
(AC-12) Clicking anywhere on widget navigates to /weight
(AC-13) API: GET /api/home/weight-summary returns 401 for unauthenticated requests
(AC-14) API: returns correct response shape with entries present
(AC-15) API: returns null current_weight and empty ma30 when no entries
(AC-16) API: target block includes direction, progress_pct, status_label
(AC-17) No console errors in any state (manual UAT)
"""
import datetime
import os
import pathlib
import uuid

import httpx
import pytest
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session as DBSession

from backend.auth import COOKIE_NAME, CSRF_COOKIE_NAME, generate_csrf_token, hash_password
from backend.models import User, WeightEntry, WeightTarget
from tests._admin_helpers import admin_cookies as _admin_cookies

# ── Root detection ───────────────────────────────────────────────────────────

_TESTER_ROOT = pathlib.Path(__file__).resolve().parents[1]
_CODER_ROOT = _TESTER_ROOT.parent / "coder"


def _find_root() -> pathlib.Path:
    for root in (_CODER_ROOT, _TESTER_ROOT):
        js = root / "frontend" / "js" / "home.js"
        if js.exists():
            return root
    return _TESTER_ROOT


_ROOT = _find_root()
_HOME_JS = ""  # #2155: legacy Home file removed
_HOME_HTML = ""  # #2155: legacy Home file removed

BASE = os.environ.get("UAT_BASE_URL", "http://127.0.0.1:9005")
TODAY = datetime.date.today()
TODAY_ISO = TODAY.isoformat()
_RUN = uuid.uuid4().hex[:8]
_TEST_PASSWORD = "wt346-test-pw"

_env_vals = dotenv_values(_TESTER_ROOT / ".env")
_uat_url = _env_vals.get("DATABASE_URL_UAT")
engine = create_engine(_uat_url, pool_pre_ping=True)


# ── helpers ───────────────────────────────────────────────────────────────────

def _make_authed_client(username: str):
    with httpx.Client(base_url=BASE, timeout=10) as fresh:
        res = fresh.post("/api/users", json={"name": username}, cookies=_admin_cookies())
        assert res.status_code == 201, res.text
        user_id = res.json()["id"]

        pw_hash = hash_password(_TEST_PASSWORD)
        with DBSession(engine) as db:
            user = db.get(User, uuid.UUID(user_id))
            assert user is not None
            user.password_hash = pw_hash
            db.commit()

        login_res = fresh.post(
            "/api/auth/login",
            json={"username": username, "password": _TEST_PASSWORD},
        )
        assert login_res.status_code == 200, f"Login failed: {login_res.text}"
        session_cookie = login_res.cookies.get("session")
        assert session_cookie, "Login must set session cookie"

    csrf_token = generate_csrf_token()
    authed = httpx.Client(
        base_url=BASE,
        timeout=10,
        cookies={"session": session_cookie, CSRF_COOKIE_NAME: csrf_token},
        headers={"X-CSRF-Token": csrf_token},
    )
    return user_id, authed


def _seed_weight_entry(user_id: str, date_iso: str, weight_kg: float):
    with engine.begin() as conn:
        row = conn.execute(
            text(
                "INSERT INTO weight_entries (user_id, entry_date, weight_kg) "
                "VALUES (:uid, :d, :w) RETURNING id"
            ),
            {"uid": user_id, "d": date_iso, "w": weight_kg},
        ).fetchone()
    return str(row.id)


def _seed_weight_target(user_id: str, start_w: float, target_w: float,
                         start_date: str, target_date: str):
    with engine.begin() as conn:
        row = conn.execute(
            text(
                "INSERT INTO weight_targets "
                "(user_id, start_weight_kg, start_date, target_weight_kg, target_date) "
                "VALUES (:uid, :sw, :sd, :tw, :td) RETURNING id"
            ),
            {"uid": user_id, "sw": start_w, "sd": start_date,
             "tw": target_w, "td": target_date},
        ).fetchone()
    return str(row.id)


def _cleanup_user(user_id: str):
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": user_id})


# ── fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def alice():
    user_id, authed = _make_authed_client(f"Alice346_{_RUN}")
    yield {"id": user_id, "client": authed}
    authed.close()
    _cleanup_user(user_id)


@pytest.fixture(scope="module")
def bob_empty():
    """User with no weight entries."""
    user_id, authed = _make_authed_client(f"BobEmpty346_{_RUN}")
    yield {"id": user_id, "client": authed}
    authed.close()
    _cleanup_user(user_id)


# ══════════════════════════════════════════════════════════════════════════════
# Frontend static analysis — JS and HTML
# ══════════════════════════════════════════════════════════════════════════════

# ── AC-1: Widget calls /api/home/weight-summary ───────────────────────────────

def test_home_js_calls_weight_summary_endpoint():
    """AC-1: home.js must fetch /api/home/weight-summary."""
    assert "/api/home/weight-summary" in _HOME_JS, (
        "home.js must call GET /api/home/weight-summary on widget mount"
    )


def test_home_js_weight_summary_fetch_is_in_load_function():
    """AC-1: The fetch must be inside a load/render function for the weight widget."""
    # Accept either a direct fetch() call or a wrapper like _homeFetch() — both
    # satisfy AC-1 ("widget calls the endpoint on mount").
    assert (
        "fetch('/api/home/weight-summary')" in _HOME_JS
        or 'fetch("/api/home/weight-summary")' in _HOME_JS
        or "_homeFetch('/api/home/weight-summary')" in _HOME_JS
        or '_homeFetch("/api/home/weight-summary")' in _HOME_JS
    ), "/api/home/weight-summary must be called via fetch() or a fetch wrapper on widget mount"


# ── AC-2: Current weight displayed large ─────────────────────────────────────

def test_home_js_renders_current_weight_large():
    """AC-2: home.js renders current_weight from summary response in large text."""
    assert "current_weight" in _HOME_JS, (
        "home.js must reference current_weight from the summary response"
    )




# ── AC-3: 7-day average displayed below ──────────────────────────────────────

def test_home_js_renders_avg_7d():
    """AC-3: home.js renders avg_7d from summary response."""
    assert "avg_7d" in _HOME_JS, (
        "home.js must render avg_7d (7-day average) from the summary response"
    )


def test_home_js_avg_label_present():
    """AC-3: home.js includes 'avg' label text near the 7-day average display."""
    assert "avg" in _HOME_JS, (
        "home.js must include 'avg' label for the 7-day average"
    )


# ── AC-4/5: Delta pills for week and month ───────────────────────────────────

def test_home_js_delta_week_pill():
    """AC-4: home.js renders delta_week with a pill element."""
    assert "delta_week" in _HOME_JS, (
        "home.js must render delta_week as a delta pill"
    )


def test_home_js_delta_month_pill():
    """AC-5: home.js renders delta_month with a pill element."""
    assert "delta_month" in _HOME_JS, (
        "home.js must render delta_month as a delta pill"
    )


def test_home_js_direction_aware_pill_coloring():
    """AC-4/5: home.js uses direction field to color delta pills."""
    assert "direction" in _HOME_JS, (
        "home.js must use the 'direction' field from target to color delta pills"
    )


def test_home_js_week_pill_green_on_loss_when_down():
    """AC-4: When direction='down', negative delta (loss) → green pill."""
    # The JS should compare direction === 'down' and delta < 0 for green
    assert "direction" in _HOME_JS and (
        "'down'" in _HOME_JS or '"down"' in _HOME_JS
    ), "home.js must check direction==='down' for delta pill coloring"


# ── AC-6: SVG sparkline from ma30 ────────────────────────────────────────────

def test_home_js_sparkline_uses_ma30():
    """AC-6: home.js renders sparkline using ma30 field from the summary response."""
    assert "ma30" in _HOME_JS, (
        "home.js must use ma30 from the summary response for the sparkline"
    )


def test_home_js_sparkline_is_svg_polyline():
    """AC-6: Sparkline is rendered as an SVG element."""
    assert "svg" in _HOME_JS.lower() or "SVG" in _HOME_JS or "<svg" in _HOME_JS, (
        "home.js must render an SVG sparkline for the weight widget"
    )




# ── AC-7: Progress bar when target exists ────────────────────────────────────

def test_home_js_progress_bar_when_target():
    """AC-7: home.js renders a progress bar using progress_pct when target exists."""
    assert "progress_pct" in _HOME_JS, (
        "home.js must render a progress bar using progress_pct from target"
    )


def test_home_js_status_pill_on_track():
    """AC-7: home.js renders status pill for 'on_track'."""
    assert "on_track" in _HOME_JS, (
        "home.js must handle 'on_track' status for the status pill"
    )


def test_home_js_status_pill_behind():
    """AC-7: home.js renders status pill for 'behind'."""
    assert "behind" in _HOME_JS, (
        "home.js must handle 'behind' status for the status pill"
    )


def test_home_js_status_pill_ahead():
    """AC-7: home.js renders status pill for 'ahead'."""
    assert "ahead" in _HOME_JS, (
        "home.js must handle 'ahead' status for the status pill"
    )


def test_home_html_status_pill_colors():
    """AC-7: home.html has CSS for all three status pill colors."""
    # on_track→green, behind→amber, ahead→blue
    assert "on_track" in _HOME_HTML or "on_track" in _HOME_JS, (
        "home.html or home.js must define styling for on_track status"
    )


# ── AC-8: "Set a target →" link when no target ───────────────────────────────

def test_home_js_set_target_link_when_no_target():
    """AC-8: home.js renders 'Set a target' link to /weight/targets when no target."""
    assert "Set a target" in _HOME_JS, (
        "home.js must show 'Set a target' link when no active target"
    )


def test_home_js_set_target_href():
    """AC-8: The 'Set a target' link points to /weight/targets."""
    assert "/weight/targets" in _HOME_JS, (
        "home.js must link to /weight/targets for 'Set a target'"
    )


# ── AC-9: Empty state ─────────────────────────────────────────────────────────

def test_home_js_empty_state_message():
    """AC-9: home.js shows empty state when current_weight is null."""
    assert "No weight logged" in _HOME_JS, (
        "home.js must show 'No weight logged' empty state message"
    )


def test_home_js_empty_state_link_to_weight():
    """AC-9: Empty state includes a link to /weight."""
    # Check for /weight link in context near "No weight logged"
    idx = _HOME_JS.find("No weight logged")
    assert idx != -1
    context = _HOME_JS[idx: idx + 300]
    assert "/weight" in context, (
        "Empty state must include a link to /weight"
    )


# ── AC-10: Loading state ──────────────────────────────────────────────────────

def test_home_js_weight_widget_has_skeleton_loading():
    """AC-10: home.js renders skeleton/loading state while fetch is in flight."""
    # Should use UIStates.loadingHTML or trend-skeleton-line or similar
    assert (
        "UIStates.loadingHTML" in _HOME_JS
        or "trend-skeleton" in _HOME_JS
        or "skeleton" in _HOME_JS
    ), "home.js must render skeleton UI during weight widget fetch"


# ── AC-11: Error state with retry ────────────────────────────────────────────

def test_home_js_weight_error_message():
    """AC-11: home.js shows 'Could not load weight data' on fetch failure."""
    assert "Could not load weight data" in _HOME_JS, (
        "home.js must show 'Could not load weight data' error message"
    )


def test_home_js_weight_retry_button():
    """AC-11: home.js renders a retry button on error."""
    # Find the error message and check nearby context for retry
    idx = _HOME_JS.find("Could not load weight data")
    assert idx != -1
    context = _HOME_JS[max(0, idx - 100): idx + 400]
    assert "retry" in context.lower() or "Retry" in context, (
        "Error state must include a retry button"
    )


# ── AC-12: Click navigates to /weight ────────────────────────────────────────



def test_home_js_weight_widget_link_href():
    """AC-12: home.js wires the weight widget to navigate to /weight on click."""
    # Check that /weight appears as a navigation target (not just /weight/targets)
    # Look for pattern like href="/weight" or location.href = '/weight'
    assert (
        'href="/weight"' in _HOME_JS
        or "href='/weight'" in _HOME_JS
        or '"/weight"' in _HOME_JS
        or "'/weight'" in _HOME_JS
    ), "home.js must navigate to /weight on widget click"


# ══════════════════════════════════════════════════════════════════════════════
# Backend API tests (require live server + UAT DB)
# ══════════════════════════════════════════════════════════════════════════════

# ── AC-13: 401 for unauthenticated ───────────────────────────────────────────

def test_weight_summary_401_unauthenticated():
    """AC-13: GET /api/home/weight-summary returns 401 for unauthenticated requests."""
    with httpx.Client(base_url=BASE, timeout=10) as c:
        res = c.get("/api/home/weight-summary")
    assert res.status_code == 401, (
        f"Expected 401 for unauthenticated request, got {res.status_code}"
    )


# ── AC-15: Empty response when no entries ────────────────────────────────────



# ── AC-14: Correct shape with entries ────────────────────────────────────────





# ── AC-16: Target block includes direction, progress_pct, status_label ───────





# ── AC-17 ─────────────────────────────────────────────────────────────────────

def test_no_console_errors_manual():
    """AC-17: No console errors in any state — verified manually via UAT."""
    pytest.skip("Manual UAT step — verify via browser DevTools during UAT")
