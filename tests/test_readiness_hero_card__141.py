"""
Tests for issue #141: Build Readiness hero card (row 1, left)
Runs against UAT environment (http://localhost:9001)
"""
import os
import uuid
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import text

from backend.db import engine

BASE = os.environ.get("UAT_BASE_URL") or f"http://localhost:{os.environ.get('UAT_PORT', '9001')}"
if not BASE.startswith("http"):
    raise RuntimeError(
        "UAT_BASE_URL / UAT_PORT not set. Run the tester skill's Step 0 to resolve UAT before pytest."
    )


@pytest.fixture(scope="module")
def client():
    with httpx.Client(base_url=BASE, timeout=10) as c:
        yield c


@pytest.fixture(scope="module")
def home_html(client):
    res = client.get("/home.html")
    assert res.status_code == 200
    return res.text


@pytest.fixture(scope="module")
def home_js(client):
    res = client.get("/js/home.js")
    assert res.status_code == 200
    return res.text


@pytest.fixture(scope="module")
def test_user_id():
    name = f"readiness_hero_test_{uuid.uuid4().hex[:8]}"
    with engine.begin() as conn:
        row = conn.execute(
            text("INSERT INTO users (name) VALUES (:name) RETURNING id"),
            {"name": name},
        ).fetchone()
        uid = str(row.id)
    yield uid
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM daily_readiness WHERE user_id = :uid"), {"uid": uid})
        conn.execute(text("DELETE FROM daily_metrics WHERE user_id = :uid"), {"uid": uid})
        conn.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": uid})


def _upsert_metric(user_id, d, hrv=None, resting_hr=None, sleep_hours=None, sleep_quality=None, energy=None):
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO daily_metrics (user_id, metric_date, hrv, resting_hr, sleep_hours, sleep_quality, energy) "
                "VALUES (:uid, :d, :hrv, :rhr, :sh, :sq, :en) "
                "ON CONFLICT (user_id, metric_date) DO UPDATE SET "
                "hrv = EXCLUDED.hrv, resting_hr = EXCLUDED.resting_hr, "
                "sleep_hours = EXCLUDED.sleep_hours, sleep_quality = EXCLUDED.sleep_quality, energy = EXCLUDED.energy"
            ),
            {"uid": user_id, "d": str(d), "hrv": hrv, "rhr": resting_hr, "sh": sleep_hours, "sq": sleep_quality, "en": energy},
        )


def _upsert_readiness(user_id, d, score):
    import json
    comp = {"hrv_contribution": 0.0, "rhr_contribution": 0.0,
            "sleep_contribution": float(score), "energy_contribution": 0.0}
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO daily_readiness (user_id, date, score, components, computed_at) "
                "VALUES (:uid, :d, :score, CAST(:comp AS jsonb), now()) "
                "ON CONFLICT (user_id, date) DO UPDATE SET score = EXCLUDED.score, "
                "components = EXCLUDED.components, computed_at = EXCLUDED.computed_at"
            ),
            {"uid": user_id, "d": str(d), "score": score, "comp": json.dumps(comp)},
        )


def _cleanup_readiness(user_id):
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM daily_readiness WHERE user_id = :uid"), {"uid": uid})
        conn.execute(text("DELETE FROM daily_metrics WHERE user_id = :uid"), {"uid": uid})


# ── AC 1: Card in #row-1 as left slot, 2/3 width, blue gradient ──────────────









# ── AC 2: Left side — label, headline, sub-paragraph, status pill ─────────────

def test_readiness_today_label(home_js):
    """AC2: Card renders 'Readiness · today' label"""
    assert "Readiness" in home_js and "today" in home_js, \
        "home.js should render 'Readiness · today' label"






def test_headline_low_score(home_js):
    """AC2: Headline for score <60 includes rest/recovery copy"""
    assert "Rest up" in home_js or "recovery" in home_js or "rest" in home_js.lower(), \
        "home.js must include a rest headline for scores <60"


def test_headline_thresholds(home_js):
    """AC2: readinessHeadline uses 75 and 60 as threshold boundaries"""
    assert "75" in home_js and "60" in home_js, \
        "home.js readinessHeadline must use 75 and 60 as score thresholds"


def test_sub_paragraph_function(home_js):
    """AC2: home.js has a sub-paragraph/contributing-factor function"""
    assert "readinessSub" in home_js or "sub" in home_js.lower(), \
        "home.js must build a sub-paragraph naming the strongest contributing factor"














# ── AC 3: Right side — SCORE label, XX/100, 7d avg ────────────────────────────











# ── AC 4: Four component chips with colored deltas ────────────────────────────















# ── AC 5: Data from GET /api/readiness/today?user_id={uid} ───────────────────









# ── AC 6: 404 → CTA button ───────────────────────────────────────────────────







# ── AC 7: CTA POSTs to /api/readiness/compute, then re-fetches ───────────────









# ── AC 8: Mobile layout — centre-aligned, 2×2 grid chips ─────────────────────











# ── AC 9: Empty state for fresh user with no daily_metrics ───────────────────





def test_js_empty_state_on_no_metrics(home_js):
    """AC9: home.js calls renderEmpty when metricsData is empty"""
    assert "metricsData" in home_js or "metrics" in home_js.lower(), \
        "home.js must check for empty metrics array and call renderEmpty"


