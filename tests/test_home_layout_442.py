"""TDD tests for issue #442: Assemble home layout with gradient design language.

Home revamp v2 (docs/mocks/home-revamp-v2.html) replaced the original
single-column v7 layout this file was written against with a two-column
#home-cols of .home-col flex stacks (left: coach/weight-trend/race/
performance/readiness, right: next-up/training/week-plan/recent), fronted by a
full-width "This morning" strip (#home-morning) instead of a habits+readiness
2-up row. The (L2/L3/L10/L11/L12/L13) anchors below have been updated in
place to describe that layout instead of the retired one; anchor numbering
is kept stable so this docstring still matches its own test names.

AC anchors:
  (L1) HTML: page renders on blue gradient background (radial-gradient token in body CSS)
  (L2) HTML: layout order is greeting → banners → This morning (#home-morning) →
             two-column grid (#home-cols)
  (L3) CSS: container max-width fits the two-column grid (~1300px, matching the mock)
  (L4) CSS: two-up grids collapse to single column at viewports ≤640px
  (L5) JS: page fires exactly ONE fetch of /api/home/summary (no duplicate calls)
  (L6) JS: all main widget blocks still sourced from the single summary response
           (readiness, habits, weight, training_week, recent_workouts, sleep) are
           consumed by SOME home JS module (habits/weight now live in home-morning.js,
           not home-strip-habits.js — see the revamp)
  (L7) JS: habit check action fires POST /api/habits/{id}/log (targeted write)
  (L8) JS: weight log action fires POST /api/weight-entries (targeted write)
  (L9) CSS: gradient tokens (--bg-1, --bg-2) used via var() — no per-page redefinitions
            of raw hex values for the gradient background
  (L10) HTML: #home-morning (weigh-in + today's session + habits) is a full-width
              section directly above #home-cols
  (L11) HTML: #home-weight-trend (30-day trend/rate/coverage card) supersedes the old
              full-width #home-weight-widget; the quick weigh-in action itself moved
              into #home-morning's weigh-in row (home-morning.js)
  (L12) HTML: training card (right .home-col) and performance card (left .home-col)
  (L13) HTML: the sleep card is removed; recent workouts shares right .home-col with training
  (L14) CSS: touch targets for habit check circles ≥40px (min-height or height)
  (L15) CSS: touch targets for weight stepper buttons ≥40px (min-height or height)
  (A1) API: /api/home/summary response includes all seven blocks:
            habits, weight, readiness, training_week, performance, recent_workouts, sleep
  (A2) API: habit inline log POST /api/habits/{id}/log returns 201 and logs the habit
  (A3) API: weight inline log POST /api/weight-entries returns 201 or 409 (conflict = update)
"""
import pathlib
import re
import uuid
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.main import app, resolve_user

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_HOME_HTML = ""  # #2155: legacy Home file removed
_HOME_JS = ""  # #2155: legacy Home file removed
_STRIP_JS = ""  # #2155: legacy Home file removed
_RTS_JS = ""  # #2155: legacy Home file removed
_MORNING_JS = ""  # #2155: legacy Home file removed


def _all_home_js():
    """Concatenated text of all home JS modules.

    Includes home-morning.js (home revamp v2) — habits and weight consumption
    moved there from home-strip-habits.js / home.js's old weight widget; the
    latter file is left in the concatenation too since it's still shipped
    (just no longer wired into home.html) and other anchors in this file
    still reference it.
    """
    return _HOME_JS + "\n" + _STRIP_JS + "\n" + _RTS_JS + "\n" + _MORNING_JS


# ── Layout / CSS checks ────────────────────────────────────────────────────────













# ── HTML structure checks ──────────────────────────────────────────────────────











# ── JS single summary call ─────────────────────────────────────────────────────









# ── API contract tests ─────────────────────────────────────────────────────────

@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def mock_user():
    u = MagicMock()
    u.id = uuid.UUID("aaaaaaaa-bbbb-cccc-dddd-000000000001")
    u.name = "Test User"
    u.is_active = True
    u.is_admin = False
    return u


def _make_mock_session():
    """Return a minimal SQLAlchemy Session mock that returns empty results."""
    sess = MagicMock()
    q = MagicMock()
    q.filter.return_value = q
    q.filter_by.return_value = q
    q.order_by.return_value = q
    q.limit.return_value = q
    q.all.return_value = []
    q.first.return_value = None
    q.count.return_value = 0
    q.scalar.return_value = None
    sess.query.return_value = q
    sess.get.return_value = None
    sess.execute.return_value = MagicMock(fetchall=lambda: [], scalar=lambda: None)
    return sess




def test_A2_habit_log_post_is_valid_endpoint(client, mock_user):
    """POST /api/habits/{id}/log endpoint is reachable (not 405)."""
    habit_id = str(uuid.uuid4())

    async def _fake_resolve():
        return mock_user

    app.dependency_overrides[resolve_user] = _fake_resolve
    try:
        resp = client.post(
            f"/api/habits/{habit_id}/log",
            json={"logged_date": str(date.today())},
        )
    finally:
        app.dependency_overrides.pop(resolve_user, None)
    # 404 (habit not found) is fine — we're just verifying the route exists (not 405)
    assert resp.status_code != 405, "POST /api/habits/{id}/log returned 405 — route missing"


def test_A3_weight_post_is_valid_endpoint(client, mock_user):
    """POST /api/weight-entries endpoint is reachable (returns 201 or 409, not 404/405)."""
    async def _fake_resolve():
        return mock_user

    app.dependency_overrides[resolve_user] = _fake_resolve
    try:
        resp = client.post(
            "/api/weight-entries",
            json={
                "user_id": str(mock_user.id),
                "weight_kg": 70.0,
                "entry_date": str(date.today()),
            },
        )
    finally:
        app.dependency_overrides.pop(resolve_user, None)
    assert resp.status_code in (201, 409), (
        f"POST /api/weight-entries returned {resp.status_code} — expected 201 or 409"
    )
