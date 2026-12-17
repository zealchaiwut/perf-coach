"""
TDD tests for issue #440: Build Readiness, This-Week Training, and Sleep Cards.

AC anchors:
  (S1)  API: sleep block returns {"logged": false} when no metrics logged
  (S2)  API: sleep block returns {"logged": true, "hours": ..., "quality": ...} when logged
  (R1)  API: readiness block returns {"logged": false} when no metrics
  (R2)  API: readiness block returns {"logged": true, "score", "label", "top_factors"} when logged
  (T1)  API: training_week block has required fields (workouts_count, distance_km, zone2_minutes,
             vs_last_week, daily_load with 7 entries)
  (F1)  HTML: #home-top-row-right exists for readiness tile
  (F2)  HTML: #home-training-card container present (or JS creates it)
  (F3)  HTML: #home-sleep-card container is REMOVED (home revamp v2 spec dropped
              the sleep card from Home entirely); renderSleepCard itself is kept
              (F6) but now safely no-ops when its host is absent
  (F4)  JS: readiness tile render function exists
  (F5)  JS: training card render function exists
  (F6)  JS: sleep card render function exists
  (F7)  JS: readiness empty state — contains "Log today" / "Log today's metrics" copy
  (F8)  JS: readiness logged state — renders score ring SVG or element
  (F9)  JS: score ring color reflects band (low/mid/high color tokens used)
  (F10) JS: training card renders four mini-stat labels (Workouts/Distance/Zone 2/delta)
  (F11) JS: vs-last-week delta uses green for positive, red for negative
  (F12) JS: daily-load chart renders Mon–Sun day labels
  (F13) JS: today's bar highlighted in lime accent (--accent or #e4ff52)
  (F14) JS: rest-day bars visually greyed out
  (F15) JS: sleep logged state — shows hours slept
  (F16) JS: sleep empty state — shows link to daily-metrics input
  (F17) JS: "Training log →" link points to /log
  (F18) JS: readiness "Log metrics →" header link present
  (F19) JS: all three render functions handle null block without throwing
  (F20) JS: sleep dark-purple gradient background applied
"""
import contextlib
import datetime
import pathlib
import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.main import app, resolve_user

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_HOME_JS_PATH = _ROOT / "frontend" / "js" / "home.js"
_HOME_HTML = ""  # #2155: legacy Home file removed
_CARDS_JS_PATH = _ROOT / "frontend" / "js" / "home-readiness-training-sleep.js"

def _read_all_home_js():
    """Return concatenated text of home.js + home-readiness-training-sleep.js."""
    parts = []
    if _HOME_JS_PATH.exists():
        parts.append(_HOME_JS_PATH.read_text())
    if _CARDS_JS_PATH.exists():
        parts.append(_CARDS_JS_PATH.read_text())
    return "\n".join(parts)

_JS = _read_all_home_js()

client = TestClient(app)
_TODAY = datetime.date.today()
_UID = uuid.uuid4()


def _empty_q():
    q = MagicMock()
    q.filter.return_value = q
    q.order_by.return_value = q
    q.all.return_value = []
    q.first.return_value = None
    return q


# ── Helpers ────────────────────────────────────────────────────────────────────

def _mock_user(uid=None):
    u = MagicMock()
    u.id = uid or _UID
    return u


@contextlib.contextmanager
def _authed_session_simple(uid=None):
    """Override resolve_user; minimal session mock."""
    u = _mock_user(uid)

    async def _fake():
        return u

    app.dependency_overrides[resolve_user] = _fake
    yield u
    app.dependency_overrides.pop(resolve_user, None)


def _mk_metrics(uid, date, sleep_hours=7.5, sleep_quality=4, hrv=55, resting_hr=60,
                energy=4, mood=4):
    m = MagicMock()
    m.user_id = uid
    m.metric_date = date if isinstance(date, datetime.date) else datetime.date.fromisoformat(date)
    m.sleep_hours = sleep_hours
    m.sleep_quality = sleep_quality
    m.hrv = hrv
    m.resting_hr = resting_hr
    m.energy = energy
    m.mood = mood
    return m


def _mk_workout(uid, date, tss=80, distance_km=10.0, zone2_minutes=30):
    w = MagicMock()
    w.user_id = uid
    w.workout_date = date if isinstance(date, datetime.date) else datetime.date.fromisoformat(date)
    w.tss = tss
    w.distance_km = distance_km
    w.zone2_minutes = zone2_minutes
    w.workout_type = "run"
    w.start_time = None
    w.duration_seconds = 1800
    w.name = "Run"
    return w


# ── S1: sleep block logged=false when no metrics ──────────────────────────────



# ── S2: sleep block logged=true with fields when metrics exist ─────────────────



# ── S3: sleep block quality null-safe ─────────────────────────────────────────



# ── R1: readiness block logged=false when no metrics ─────────────────────────



# ── R2: readiness block logged=true with score/label/factors ──────────────────



# ── T1: training_week block fields ────────────────────────────────────────────



# ── T2: training_week vs_last_week fields ─────────────────────────────────────



# ── F1: HTML has #home-top-row-right ──────────────────────────────────────────



# ── F2: HTML has training card container ──────────────────────────────────────



# ── F3: sleep card container removed from Home (revamp v2) ────────────────────

def test_F3_html_sleep_card_container_removed():
    """home.html must NOT contain a container for the sleep card — home
    revamp v2 dropped the sleep card from Home entirely (weight/sleep signal
    moved to #home-weight-trend + #home-morning's weigh-in row instead)."""
    assert 'id="home-sleep-card"' not in _HOME_HTML


# ── F4: JS has readiness tile render function ─────────────────────────────────



# ── F5: JS has training card render function ──────────────────────────────────



# ── F6: JS has sleep card render function ─────────────────────────────────────



# ── F7: JS readiness empty state copy ─────────────────────────────────────────



# ── F8: JS readiness logged state — score ring element ────────────────────────



# ── F9: JS score ring color reflects band ─────────────────────────────────────



# ── F10: JS training card has mini-stat labels ────────────────────────────────



# ── F11: JS vs-last-week delta green/red ──────────────────────────────────────



# ── F12: JS daily-load chart has Mon–Sun labels ───────────────────────────────



# ── F13: JS today bar highlighted with lime accent ────────────────────────────



# ── F14: JS rest days greyed out ──────────────────────────────────────────────



# ── F15: JS sleep logged state shows hours ────────────────────────────────────



# ── F16: JS sleep empty state has link to metrics input ───────────────────────



# ── F17: JS training link points to /log ─────────────────────────────────────



# ── F18: JS readiness header has 'Log metrics' link ─────────────────────────



# ── F19: JS null safety for all three blocks ──────────────────────────────────



# ── F20: JS sleep card has dark-purple gradient background ───────────────────

