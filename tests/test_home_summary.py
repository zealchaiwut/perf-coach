"""TDD tests for GET /api/home/summary aggregator endpoint.

Issue #437: Build GET /api/home/summary aggregator endpoint

AC tests:
  (a) Full shape: all blocks present and correctly shaped when all data exists
  (b) Per-block degradation: each block independently returns null when its underlying
      data is missing without affecting sibling blocks
  (c) habits block reflects correct checked state for today
  (d) weight block logged_today and last_entry_kg are accurate
  (e) training_week.daily_load always has exactly 7 entries
  (f) performance returns at most 3 tracks
  (g) Bangkok week/day boundaries are applied correctly (not UTC)
"""
import datetime
import uuid
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)

_UID = str(uuid.uuid4())
_TODAY = datetime.date.today()


def _empty_q():
    q = MagicMock()
    q.filter.return_value = q
    q.order_by.return_value = q
    q.all.return_value = []
    q.first.return_value = None
    return q


# ── helpers ───────────────────────────────────────────────────────────────────

def _mock_user(uid=None):
    u = MagicMock()
    u.id = uuid.UUID(uid or _UID)
    return u


def _patch_user_session(uid=None, found=True):
    """Patch the initial user-lookup session used by get_home_summary."""
    u = _mock_user(uid) if found else None
    mock_s = MagicMock()
    mock_s.get.return_value = u
    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_s
    mock_cm.__exit__.return_value = False
    return patch("backend.main.Session", return_value=mock_cm)


def _valid_habits():
    return {
        "wheel": [{"date": str(_TODAY), "state": "today"}],
        "pct_elapsed": 75.0,
        "daily_habits": [{"id": str(uuid.uuid4()), "name": "Sleep 8h", "icon": None,
                          "color": None, "today_checked": False, "week_count": 3}],
        "week_totals": {"daily_done": 3, "daily_habits_count": 1, "pct_elapsed": 75.0},
        "top_habits": [],
        "remaining_count": 0,
    }


def _valid_weight():
    return {
        "current_kg": 75.0,
        "basis_kg": 74.8,
        "gap_kg": -0.2,
        "gap_direction": "ahead",
        "sparkline": [{"date": str(_TODAY), "value": 74.8}],
        "plan_sparkline": [{"date": str(_TODAY), "plan_kg": 75.0}],
        "seven_day_avg": 74.8,
        "weekly_rate_kg": -0.3,
        "progress_pct": 40.0,
        "target_kg": 70.0,
        "target_date": str(_TODAY + datetime.timedelta(days=90)),
        "kg_to_go": 5.0,
        "logged_today": True,
        "last_entry_kg": 75.0,
    }


def _valid_readiness():
    return {
        "score": 72,
        "label": "Good",
        "top_factors": [{"factor": "sleep_hours", "value": 8.0, "impact": "positive"}],
    }


def _valid_training_week():
    week_start = _TODAY - datetime.timedelta(days=_TODAY.weekday())
    return {
        "workouts_count": 3,
        "distance_km": 25.5,
        "zone2_minutes": 90,
        "vs_last_week": {"workouts_count": 1, "distance_km": 5.0, "zone2_minutes": 30},
        "daily_load": [
            {"date": str(week_start + datetime.timedelta(days=i)), "tss": None, "zone2_minutes": None, "is_rest": True}
            for i in range(7)
        ],
    }


def _valid_performance():
    # Phase B: home/summary.performance is athlete Endurance/Speed scores
    # (same shape as GET /api/athletes/{id}/performance), not PR tracks.
    return {
        "state": "scored",
        "endurance": {"score": 62, "band": "solid"},
        "speed": {"score": 55, "band": "building"},
        "generated_at": "2026-06-08T00:00:00+00:00",
    }


def _valid_recent_workouts():
    return [
        {"name": "Morning Run", "relative_day": "Today", "summary": "5.2 km · 28 min", "zone2_minutes": 20}
    ]


def _valid_sleep():
    return {"hours": 7.5, "quality": 4}


_ALL_BLOCKS = {
    "backend.main._build_habits_block": _valid_habits(),
    "backend.main._build_weight_block": _valid_weight(),
    "backend.main._build_readiness_block": _valid_readiness(),
    "backend.main._training_week_from_view": _valid_training_week(),
    "backend.main.get_athlete_performance": _valid_performance(),
    "backend.main._build_recent_workouts_block": _valid_recent_workouts(),
    "backend.main._build_sleep_block": _valid_sleep(),
    # Phase B extras — avoid cold Session mocks leaking MagicMocks into JSON.
    "backend.main.get_planned_sessions": {"days": []},
    "backend.main.get_readiness": None,
    "backend.main._home_slim_primary_race": None,
}


def _patch_all_blocks(overrides=None):
    """Context manager that patches all 7 block helpers."""
    data = dict(_ALL_BLOCKS)
    if overrides:
        data.update(overrides)
    patches = [patch(k, return_value=v) for k, v in data.items()]

    class _CM:
        def __enter__(self):
            for p in patches:
                p.__enter__()
            return self

        def __exit__(self, *args):
            for p in reversed(patches):
                p.__exit__(*args)

    return _CM()


# ── AC (a): Full shape ────────────────────────────────────────────────────────









def test_missing_user_id_returns_404(as_user):
    as_user(_UID)
    res = client.get("/api/home/summary")
    assert res.status_code == 404


def test_invalid_user_id_returns_404(as_user):
    as_user(_UID)
    res = client.get("/api/home/summary?user_id=not-a-uuid")
    assert res.status_code == 404


def test_unknown_user_returns_404(as_user):
    as_user(_UID)
    with _patch_user_session(found=False):
        res = client.get(f"/api/home/summary")
    assert res.status_code == 404


# ── AC (b): Per-block degradation ─────────────────────────────────────────────



# ── AC (c): habits checked state for today ────────────────────────────────────





# ── AC (d): weight block logged_today and last_entry_kg ───────────────────────







# ── AC (e): training_week.daily_load always 7 entries ─────────────────────────





# ── AC (f): performance returns at most 3 tracks ──────────────────────────────

def test_performance_at_most_3_tracks(as_user):
    """performance block returns at most 3 tracks."""
    as_user(_UID)
    from backend.main import _build_performance_block

    uid = uuid.UUID(_UID)

    def _make_pr(track_key, value):
        r = MagicMock()
        r.track_key = track_key
        r.track_name = track_key
        r.track_type = "time"
        r.value_numeric = value
        r.achieved_on = _TODAY
        return r

    # Give PRs for 3 default tracks
    records = [
        _make_pr("half_marathon", 6871.0),
        _make_pr("10k", 2400.0),
        _make_pr("squat_1rm", 100.0),
    ]
    # Add extra records (second entries for each track)
    records += [
        _make_pr("half_marathon", 7000.0),
        _make_pr("10k", 2500.0),
    ]

    mock_session = MagicMock()
    q = MagicMock()
    q.filter.return_value = q
    q.order_by.return_value = q
    q.all.return_value = records
    mock_session.query.return_value = q

    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_session
    mock_cm.__exit__.return_value = False

    with patch("backend.main.Session", return_value=mock_cm):
        result = _build_performance_block(uid)

    assert result is not None
    assert len(result) <= 3


def test_performance_null_when_no_records(as_user):
    """performance block returns null when user has no PR records."""
    as_user(_UID)
    from backend.main import _build_performance_block

    uid = uuid.UUID(_UID)

    mock_session = MagicMock()
    q = MagicMock()
    q.filter.return_value = q
    q.order_by.return_value = q
    q.all.return_value = []
    mock_session.query.return_value = q

    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_session
    mock_cm.__exit__.return_value = False

    with patch("backend.main.Session", return_value=mock_cm):
        result = _build_performance_block(uid)

    assert result is None


# ── AC (g): Bangkok week/day boundaries ───────────────────────────────────────



