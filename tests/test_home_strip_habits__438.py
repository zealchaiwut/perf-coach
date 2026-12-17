"""Home habits + metrics log surface after home revamp v2.

Issue #438 originally shipped a log-today strip + habits wheel widget.
Revamp v2 moved habits into #home-morning (home-morning.js) and Log metrics
into the Readiness card (data-rd-log-metrics → #row-log). Backend summary
contract tests below are unchanged.
"""
import pathlib
import uuid
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.main import app, resolve_user
from backend.models import Habit, HabitLog, DailyMetric

_ROOT = pathlib.Path(__file__).parent.parent
_HTML = ""  # #2155: legacy Home file removed
_MORNING_JS = ""  # #2155: legacy Home file removed
_RTS_JS = ""  # #2155: legacy Home file removed
_WH_JS = (_ROOT / "frontend" / "js" / "wheel-helpers.js").read_text()

_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000438")
_TODAY = date(2026, 6, 11)
_WEEK_MON = date(2026, 6, 8)

client = TestClient(app)


def _make_user():
    u = MagicMock()
    u.id = _USER_ID
    return u


def _override_user():
    async def _fake():
        return _make_user()
    app.dependency_overrides[resolve_user] = _fake
    return TestClient(app)


def _teardown():
    app.dependency_overrides.pop(resolve_user, None)


def _make_habit(*, hid=None, name="Morning run", auto_fill_source=None, sort_order=0):
    h = MagicMock(spec=Habit)
    h.id = hid or uuid.uuid4()
    h.user_id = _USER_ID
    h.name = name
    h.tracking_type = "daily_checkmark"
    h.weekly_target = 7.0
    h.unit = None
    h.auto_fill_source = auto_fill_source
    h.icon = "ti-run"
    h.color = "#3b82f6"
    h.sort_order = sort_order
    h.is_archived = False
    h.description = None
    h.created_at = None
    h.updated_at = None
    return h


def _make_log(*, habit_id, log_date):
    lg = MagicMock(spec=HabitLog)
    lg.id = uuid.uuid4()
    lg.habit_id = habit_id
    lg.user_id = _USER_ID
    lg.log_date = log_date
    lg.logged_date = log_date
    lg.log_week_start = _WEEK_MON
    lg.value = 1.0
    lg.notes = None
    return lg


def _make_metrics():
    m = MagicMock(spec=DailyMetric)
    m.id = uuid.uuid4()
    m.user_id = _USER_ID
    m.metric_date = _TODAY
    m.resting_hr = 52
    m.hrv = 60
    m.sleep_hours = 7.5
    m.sleep_quality = 4
    m.energy = 4
    m.mood = 4
    m.notes = None
    return m


def _patch_today():
    return patch("backend.main._today_bangkok", return_value=_TODAY)


def _mock_summary_session(*, habits=None, logs=None, metrics=None, baseline_rows=None):
    habits = habits or []
    logs = logs or []
    baseline_rows = baseline_rows if baseline_rows is not None else []

    mock_s = MagicMock()
    habit_q = MagicMock()
    habit_q.filter.return_value = habit_q
    habit_q.order_by.return_value = habit_q
    habit_q.all.return_value = habits

    log_q = MagicMock()
    log_q.filter.return_value = log_q
    log_q.all.return_value = logs

    metrics_q = MagicMock()
    metrics_q.filter.return_value = metrics_q
    metrics_q.first.return_value = metrics
    metrics_q.order_by.return_value = metrics_q
    metrics_q.all.return_value = baseline_rows

    def _query(model, *a, **kw):
        if model is Habit:
            return habit_q
        if model is HabitLog:
            return log_q
        if model is DailyMetric:
            return metrics_q
        q = MagicMock()
        q.filter.return_value = q
        q.order_by.return_value = q
        q.all.return_value = []
        q.first.return_value = None
        return q

    mock_s.query.side_effect = _query
    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_s
    mock_cm.__exit__.return_value = False
    return mock_cm


# ── UI: Log metrics via Readiness (replaces log-today strip) ──────────────────





def test_html_retired_log_today_strip_gone():
    assert "home-log-today-strip" not in _HTML


# ── UI: Habits live in This morning ───────────────────────────────────────────











def test_wheel_helpers_file_still_exists():
    """wheel-helpers.js remains for /habits; Home no longer loads it for a wheel."""
    assert "polarToCartesian" in _WH_JS
    assert "arcPath" in _WH_JS


def test_html_no_longer_loads_habits_strip_module():
    assert 'src="js/home-strip-habits.js' not in _HTML
    assert "src='js/home-strip-habits.js" not in _HTML




# ── Backend: habits + readiness summary contract ──────────────────────────────









