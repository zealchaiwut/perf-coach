"""Tests for home widget endpoints.

Issue #348: GET /api/home/recent-workouts
  AC (a)-(f): shape, limit validation, relative_date, sort, empty, has_more

Issue #349: GET /api/home/weight-summary
  AC (a) shape with current weight present
  AC (b) nulls when no weight entries
  AC (c) sparkline length=30, nulls for days with no data
  AC (d) target block when active target exists
  AC (e) target is null when no active target
  AC (f) graceful empty-defaults when weight_entries table absent

Issue #350: GET /api/home/personal-records
  AC (a) response shape matches spec
  AC (b) tracks filter returns only requested tracks
  AC (c) time formatting: 6871s → "1:54:31"
  AC (d) trend "improving" for faster time record
  AC (e) trend "stable" within 1% threshold
  AC (f) graceful empty response when personal_records table absent
  AC (g) graceful empty response when user has no records

Issue #351: GET /api/home/readiness
  AC (a) response has expected shape
  AC (b) score is null when no daily_metrics row for queried date
  AC (c) all-average values yield score ≈ 50
  AC (d) great sleep + great HRV yields score > 70
  AC (e) score_label correct at every boundary value (19, 20, 39, 40, 59, 60, 79, 80)
  AC (f) rolling_baseline excludes the queried date, covers only prior 7 days
  AC (g) contributors array contains exactly 4 factors
"""
import datetime
import uuid
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import exc as _sa_exc

from backend.main import app
from backend.models import WeightEntry, WeightTarget

client = TestClient(app)

TODAY = datetime.date.today()
_UID = str(uuid.uuid4())


def _make_workout(workout_date=None, **kwargs):
    w = MagicMock()
    w.id = uuid.uuid4()
    w.workout_date = workout_date or TODAY
    w.workout_type = kwargs.get("workout_type", "Run")
    w.name = kwargs.get("name", "Morning Run")
    w.distance_km = kwargs.get("distance_km", None)
    w.duration_seconds = kwargs.get("duration_seconds", None)
    w.avg_hr = kwargs.get("avg_hr", None)
    w.tss = kwargs.get("tss", None)
    w.source = kwargs.get("source", None)
    w.stryd_activity_pk = kwargs.get("stryd_activity_pk", None)
    w.created_at = datetime.datetime.now(datetime.timezone.utc)
    return w


def _patch_session(workouts, user=None):
    """Patch backend.main.Session to return mock user + workouts."""
    mock_user = user or MagicMock()
    mock_user.id = uuid.UUID(_UID)

    mock_session = MagicMock()
    mock_session.get.return_value = mock_user

    workout_query = MagicMock()
    workout_query.filter.return_value = workout_query
    workout_query.order_by.return_value = workout_query
    workout_query.limit.return_value = workout_query
    workout_query.all.return_value = workouts
    mock_session.query.return_value = workout_query

    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_session
    mock_cm.__exit__.return_value = False

    return patch("backend.main.Session", return_value=mock_cm)


# ── AC (a): response shape ────────────────────────────────────────────────────









# ── AC (b): limit=11 returns 422 ─────────────────────────────────────────────







# ── AC (c): relative_date computation ────────────────────────────────────────











# ── AC (d): sort order most-recent-first ─────────────────────────────────────



# ── AC (e): empty result ──────────────────────────────────────────────────────



# ── AC (f): has_more ──────────────────────────────────────────────────────────







# ── Unknown user returns 404 ──────────────────────────────────────────────────

def test_unknown_user_returns_404(as_user):
    as_user(_UID)
    mock_session = MagicMock()
    mock_session.get.return_value = None

    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_session
    mock_cm.__exit__.return_value = False

    with patch("backend.main.Session", return_value=mock_cm):
        res = client.get(f"/api/home/recent-workouts")
    assert res.status_code == 404


def test_invalid_user_id_returns_404(as_user):
    as_user(_UID)
    res = client.get("/api/home/recent-workouts?user_id=not-a-uuid")
    assert res.status_code == 404


# ── Issue #349: GET /api/home/weight-summary ─────────────────────────────────

_W_UID = str(uuid.uuid4())
_TODAY = datetime.date.today()


def _make_entry(entry_date, weight_kg):
    e = MagicMock()
    e.entry_date = entry_date
    e.weight_kg = Decimal(str(weight_kg))
    return e


def _make_target(target_weight_kg, target_date, start_weight_kg, start_date):
    t = MagicMock()
    t.target_weight_kg = Decimal(str(target_weight_kg))
    t.target_date = target_date
    t.start_weight_kg = Decimal(str(start_weight_kg))
    t.start_date = start_date
    t.status = "active"
    return t


def _patch_weight_session(entries, target=None, user_exists=True):
    mock_user = MagicMock()
    mock_user.id = uuid.UUID(_W_UID)

    mock_session = MagicMock()
    mock_session.get.return_value = mock_user if user_exists else None

    entry_q = MagicMock()
    entry_q.filter.return_value = entry_q
    entry_q.order_by.return_value = entry_q
    entry_q.all.return_value = entries

    target_q = MagicMock()
    target_q.filter.return_value = target_q
    target_q.first.return_value = target

    def _query(model):
        if model is WeightEntry:
            return entry_q
        return target_q

    mock_session.query.side_effect = _query

    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_session
    mock_cm.__exit__.return_value = False

    return patch("backend.main.Session", return_value=mock_cm)


# ── Personal Records widget tests (issue #350) ────────────────────────────────

_PR_UID = str(uuid.uuid4())
_PR_TODAY = datetime.date.today()


def _make_pr(track_key="half_marathon", track_name="Half Marathon", track_type="time",
             value_numeric=6871.0, achieved_on=None):
    r = MagicMock()
    r.id = uuid.uuid4()
    r.track_key = track_key
    r.track_name = track_name
    r.track_type = track_type
    r.value_numeric = value_numeric
    r.achieved_on = achieved_on or _PR_TODAY
    return r


def _patch_pr_session(records, user_found=True, raise_on_all=None):
    mock_user = MagicMock()
    mock_user.id = uuid.UUID(_PR_UID)

    mock_session = MagicMock()
    mock_session.get.return_value = mock_user if user_found else None

    pr_query = MagicMock()
    pr_query.filter.return_value = pr_query
    pr_query.order_by.return_value = pr_query
    if raise_on_all is not None:
        pr_query.all.side_effect = raise_on_all
    else:
        pr_query.all.return_value = records
    mock_session.query.return_value = pr_query

    mock_cm2 = MagicMock()
    mock_cm2.__enter__.return_value = mock_session
    mock_cm2.__exit__.return_value = False

    return patch("backend.main.Session", return_value=mock_cm2)


# AC (a): returns expected shape with current weight present
def test_weight_summary_shape(as_user):
    as_user(_UID)
    entry = _make_entry(_TODAY, 75.0)
    with _patch_weight_session([entry]):
        res = client.get(f"/api/home/weight-summary?user_id={_W_UID}")
    assert res.status_code == 200
    body = res.json()
    for key in ("current_weight", "current_date", "moving_avg_7d_kg",
                "delta_7d_kg", "delta_30d_kg", "target", "sparkline"):
        assert key in body, f"missing key: {key}"
    assert isinstance(body["current_weight"], float)
    assert body["current_weight"] == 75.0
    assert body["current_date"] == str(_TODAY)


# AC (b): returns nulls cleanly when no weight entries exist
def test_weight_summary_no_entries(as_user):
    as_user(_UID)
    with _patch_weight_session([]):
        res = client.get(f"/api/home/weight-summary?user_id={_W_UID}")
    assert res.status_code == 200
    body = res.json()
    assert body["current_weight"] is None
    assert body["moving_avg_7d_kg"] is None
    assert body["delta_7d_kg"] is None
    assert body["delta_30d_kg"] is None
    assert body["current_date"] is None
    assert body["target"] is None
    assert len(body["sparkline"]) == 30
    assert all(v is None for v in body["sparkline"])


# AC (c): sparkline length is exactly 30, nulls for days with no data
def test_weight_summary_sparkline_length(as_user):
    as_user(_UID)
    entry = _make_entry(_TODAY, 75.0)
    with _patch_weight_session([entry]):
        res = client.get(f"/api/home/weight-summary?user_id={_W_UID}")
    sparkline = res.json()["sparkline"]
    assert len(sparkline) == 30
    assert sparkline[-1] is not None  # today's MA is non-null
    assert all(v is None for v in sparkline[:-1])  # older days have no data


# AC (d): target block populated correctly when active target exists


# AC (e): target is null when no active target exists


# AC (f): graceful empty-defaults when weight_entries table absent
def test_weight_summary_table_absent(as_user):
    as_user(_UID)
    mock_user = MagicMock()
    mock_user.id = uuid.UUID(_W_UID)

    mock_session = MagicMock()
    mock_session.get.return_value = mock_user
    mock_session.query.side_effect = _sa_exc.OperationalError(
        "no such table: weight_entries", "SELECT 1", None, None
    )

    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_session
    mock_cm.__exit__.return_value = False

    with patch("backend.main.Session", return_value=mock_cm):
        res = client.get(f"/api/home/weight-summary?user_id={_W_UID}")

    assert res.status_code == 200
    body = res.json()
    assert body["current_weight"] is None
    assert body["moving_avg_7d_kg"] is None
    assert body["delta_7d_kg"] is None
    assert body["delta_30d_kg"] is None
    assert body["current_date"] is None
    assert body["target"] is None
    assert body["sparkline"] == []


# (a) response shape matches spec


# (b) tracks filter returns only requested tracks


# (c) time formatting: 6871 → "1:54:31"


# (d) trend "improving" for a faster time record


# (e) trend "stable" when values are within 1% threshold


# (f) graceful empty response when personal_records table is absent


# (g) graceful empty response when user has no records


# ── Home readiness widget tests (issue #351) ──────────────────────────────────

_RDY_UID = str(uuid.uuid4())
_RDY_TODAY = datetime.date.today()


def _make_daily_metric(metric_date=None, sleep_hours=7.0, hrv=60, resting_hr=60, mood=3, energy=3,
                        sleep_quality=None):
    m = MagicMock()
    m.metric_date = metric_date or _RDY_TODAY
    m.sleep_hours = Decimal(str(sleep_hours)) if sleep_hours is not None else None
    m.hrv = hrv
    m.resting_hr = resting_hr
    m.mood = mood
    m.energy = energy
    # get_home_readiness (#1348, commit 16ccab9c) reads sleep_quality, not
    # sleep_hours, for the readiness score's sleep component — sleep_hours
    # here is display-only. Callers that don't care about the readiness score
    # leave sleep_quality unset, which historically meant an unconfigured
    # MagicMock: float(m.sleep_quality) silently evaluated to 1.0 (worst
    # possible), not the neutral/omitted value the callers assumed. Keeping
    # that default preserves every existing test's behavior exactly; pass
    # sleep_quality explicitly when a test's assertion actually depends on it.
    m.sleep_quality = sleep_quality if sleep_quality is not None else 1.0
    return m


def _patch_readiness_session(user_found=True, metrics_row=None, baseline_rows=None):
    mock_user = MagicMock()
    mock_user.id = uuid.UUID(_RDY_UID)

    mock_session = MagicMock()
    mock_session.get.return_value = mock_user if user_found else None

    query_chain = MagicMock()
    query_chain.filter.return_value = query_chain
    query_chain.first.return_value = metrics_row
    query_chain.all.return_value = baseline_rows or []
    mock_session.query.return_value = query_chain

    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_session
    mock_cm.__exit__.return_value = False

    return patch("backend.main.Session", return_value=mock_cm)


# (a) response has expected shape


# (b) score null when no daily_metrics row


# (c) all-average values yield score ≈ 50


# (d) great sleep + great HRV yields score > 70


# (e) score_label correct at every boundary
@pytest.mark.parametrize("score,expected_label", [
    (19, "Recovery"),
    (20, "Caution"),
    (39, "Caution"),
    (40, "OK"),
    (59, "OK"),
    (60, "Good"),
    (79, "Good"),
    (80, "Excellent"),
    (None, "No data"),
])
def test_readiness_score_label_boundaries(score, expected_label):
    from backend.main import _readiness_score_label
    assert _readiness_score_label(score) == expected_label


# (f) rolling_baseline excludes queried date, covers only prior 7 days


# (g) contributors array contains exactly 4 factors


# ── Home weekly-summary widget tests (issue #352) ─────────────────────────────

_WK_UID = str(uuid.uuid4())
_WK_START = datetime.date(2026, 6, 2)   # Monday
_WK_END = datetime.date(2026, 6, 8)     # Sunday
_WK_PREV_START = datetime.date(2026, 5, 26)  # Previous Monday


def _make_wk_workout(workout_date, workout_type="run", distance_km=None,
                      duration_seconds=None, tss=None, elevation_m=None):
    w = MagicMock()
    w.id = uuid.uuid4()
    w.workout_date = workout_date
    w.workout_type = workout_type
    w.distance_km = Decimal(str(distance_km)) if distance_km is not None else None
    w.duration_seconds = duration_seconds
    w.tss = tss
    w.elevation_m = elevation_m
    return w


def _patch_wk_session(workouts, user_found=True):
    mock_user = MagicMock()
    mock_user.id = uuid.UUID(_WK_UID)
    mock_session = MagicMock()
    mock_session.get.return_value = mock_user if user_found else None
    q = MagicMock()
    q.filter.return_value = q
    q.all.return_value = workouts
    mock_session.query.return_value = q
    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_session
    mock_cm.__exit__.return_value = False
    return patch("backend.main.Session", return_value=mock_cm)


# (a) returns 7-day window with correct schema


# (b) by_type counts correct


# (c) distance_km and tss sums correct


# (d) vs_prev_week deltas correct


# (e) daily_load has exactly 7 entries with date/tss/is_rest


# (f) rest_days counts correctly


# (g) graceful degradation when distance/duration/tss columns absent


# (h) week boundaries computed in Bangkok time — default week_start is Monday


# 404 cases (AC: user_id missing or unknown returns 404)


def test_weekly_summary_unknown_user_returns_404(as_user):
    as_user(_UID)
    with _patch_wk_session([], user_found=False):
        res = client.get(f"/api/home/weekly-summary?user_id={_WK_UID}")
    assert res.status_code == 404
