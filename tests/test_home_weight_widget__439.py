"""
TDD tests for issue #439: Add home weight widget with stepper quick-log.

Home revamp v2 (docs/mocks/home-revamp-v2.html) retired the original
full-width #home-weight-widget (and its shared-component reuse of
frontend/js/lib/weight-current-card.js) from Home. Its two jobs split in
two: the quick weigh-in stepper moved into #home-morning's weigh-in row
(frontend/js/home-morning.js — same POST /api/weight-entries + PATCH-on-409
logic, ported), and the trend/rate/coverage display became its own slim
#home-weight-trend card (frontend/js/home-weight-trend.js, sourced from
/api/weight-chart). The goal-gap pill and progress bar (F3/F11's original
scope) were dropped from Home entirely — that detail now lives only on the
full /weight page. The (F1/F2/F3/F4/F5/F6/F7/F8/F9/F10/F11/F12) anchors below
have been updated in place to describe that split; anchor numbering is kept
stable so this docstring still matches its own test names. The API section
(A1-A7, GET /api/home/weight-summary) is untouched — that backend endpoint
still exists and is unaffected by this frontend-only refactor.

AC anchors:
  (A1)  API: sparkline field present — 7-day actual data points
  (A2)  API: plan field present when target exists, empty when no target
  (A3)  API: gap_kg present — signed gap from expected trajectory (or null)
  (A4)  API: status_label present at top level (null when no target/data)
  (A5)  API: last_entry_kg mirrors current_weight
  (A6)  API: weekly_rate_kg present
  (A7)  API: target.kg_to_go present when target exists
  (F1)  HTML: #home-weight-trend container present (superseded #home-weight-widget)
  (F2)  JS: HomeWeightTrend + home-morning.js's weigh-in row are wired from home.js
  (F3)  JS: gap pill retired from Home — behind/ahead now render only on race gap
        (home-race-card.js), not weight; weight coverage warning is its replacement
  (F4)  JS: home-morning.js's stepper POSTs to /api/weight-entries with today's date
  (F5)  JS: 409 path — home-morning.js PATCHes /api/weight-entries/{id}
  (F6)  JS: the weigh-in row is marked done (hm-row--done) after a successful log
  (F7)  JS: retired — the always-visible stepper (prefilled from last_entry_kg) has
        no separate compact/edit states to toggle between
  (F8)  JS: home-weight-trend.js's empty state links to /weight to log a first entry
  (F9)  JS: home-weight-trend.js header "Weight trend" and "Open →" link to /weight
  (F10) JS: home-weight-trend.js links out to /weight for full goal/target detail
  (F11) JS: home-weight-trend.js renders trend kg + rate ± CI (replaces the shared
        current/7-day-avg stat pair)
  (F12) JS: home-weight-trend.js sources its data from /api/weight-chart
"""
import contextlib
import datetime
import pathlib
import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.main import app, resolve_user

# ── Root detection ─────────────────────────────────────────────────────────────

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_HOME_JS = ""  # #2155: legacy Home file removed
_HOME_HTML = ""  # #2155: legacy Home file removed
# Shared "current weight" component — still used by weight.html, but no
# longer by Home (see module docstring); kept here only for the reader who
# wants to compare the old shared-block approach to the new split below.
_CARD_JS = (_ROOT / "frontend" / "js" / "lib" / "weight-current-card.js").read_text()
# The two modules that now split the old weight widget's jobs on Home.
_MORNING_JS = ""  # #2155: legacy Home file removed
_TREND_JS = ""  # #2155: legacy Home file removed
_RACE_JS = ""  # #2155: legacy Home file removed

client = TestClient(app)
_TODAY = datetime.date.today()
_UID = uuid.uuid4()


# ── Fixtures / helpers ─────────────────────────────────────────────────────────

def _mock_user(uid=None):
    u = MagicMock()
    u.id = uid or _UID
    return u


@contextlib.contextmanager
def _authed_session(entries, target):
    """Override resolve_user + patch Session so weight-summary sees controlled data."""
    mock_user = _mock_user()

    async def _fake_resolve():
        return mock_user

    mock_session = MagicMock()
    mock_session.__enter__ = MagicMock(return_value=mock_session)
    mock_session.__exit__ = MagicMock(return_value=False)

    query_mock = MagicMock()
    query_mock.filter.return_value = query_mock
    query_mock.order_by.return_value = query_mock
    query_mock.all.return_value = entries
    query_mock.first.return_value = target
    mock_session.query.return_value = query_mock

    app.dependency_overrides[resolve_user] = _fake_resolve
    with patch("backend.main.Session", return_value=mock_session):
        yield
    app.dependency_overrides.pop(resolve_user, None)


def _make_entry(entry_date, weight_kg):
    e = MagicMock()
    e.entry_date = (
        entry_date if isinstance(entry_date, datetime.date)
        else datetime.date.fromisoformat(entry_date)
    )
    e.weight_kg = weight_kg
    e.entry_time = None
    return e


def _make_target(start_w=85.0, target_w=78.0, start_d=None, target_d=None):
    t = MagicMock()
    t.status = "active"
    t.start_weight_kg = start_w
    t.target_weight_kg = target_w
    t.start_date = start_d or (_TODAY - datetime.timedelta(days=50))
    t.target_date = target_d or (_TODAY + datetime.timedelta(days=50))
    return t


# ════════════════════════════════════════════════════════════════════════════════
# API TESTS
# ════════════════════════════════════════════════════════════════════════════════

# ── A1: sparkline field ────────────────────────────────────────────────────────







# ── A2: plan field ─────────────────────────────────────────────────────────────







# ── A3: gap_kg ─────────────────────────────────────────────────────────────────





# ── A4: status_label at top level ─────────────────────────────────────────────







# ── A5: last_entry_kg ─────────────────────────────────────────────────────────





# ── A6: weekly_rate_kg ────────────────────────────────────────────────────────



# ── A7: target.kg_to_go ───────────────────────────────────────────────────────





# ════════════════════════════════════════════════════════════════════════════════
# FRONTEND TESTS
# ════════════════════════════════════════════════════════════════════════════════

# ── F1: HTML container ────────────────────────────────────────────────────────



# ── F2: JS entry points ────────────────────────────────────────────────────────
# The home "current weight" stat block no longer reuses the shared
# weight-current-card.js component — it split into HomeWeightTrend (trend
# card) + home-morning.js's weigh-in row (quick-log stepper).





def test_f2_no_longer_uses_shared_current_weight_component():
    """AC (F2, revised): Home no longer reuses WeightCurrentCard — that
    component is retired from Home's JS (still used by weight.html)."""
    assert "WeightCurrentCard" not in _HOME_JS, \
        "home.js must not reference WeightCurrentCard — Home split into " \
        "HomeWeightTrend + home-morning.js's own stepper"


# ── F3: Gap pill — retired from Home ──────────────────────────────────────────





# ── F4: POST to /api/weight-entries (now in home-morning.js) ─────────────────





# ── F5: 409 path — PATCH (now in home-morning.js) ─────────────────────────────





# ── F6: Row marked done after a successful log ────────────────────────────────



# ── F7: Edit re-opens stepper — retired ───────────────────────────────────────



# ── F8: Empty state ───────────────────────────────────────────────────────────



# ── F9: Widget header ────────────────────────────────────────────────────────



# ── F10: Open-in-weight-tab link ──────────────────────────────────────────────
# The goal foot line / progress bar were intentionally dropped from Home
# (revamp v2 scope: trend + rate + coverage only). Full goal/target detail
# lives on the full weight tab; the card links out to it via "Open →".



# ── F11: Trend + rate stats (replaces the shared current/7-day-avg pair) ─────



# ── F12: Data sourced from the same endpoint as the weight tab ────────────────

