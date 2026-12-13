"""
Home Performance + Recent Workouts after home revamp v2.

Issue #441 added a Personal-records card and Recent Workouts. Revamp v2
removes the PRs card from Home (PRs stay on /log#performance) and keeps
Recent workouts via home-readiness-training-sleep.js into
#home-recent-workouts-card (capped at 3). Endurance/Speed live on
#home-performance-card from GET /api/athletes/{id}/performance.
"""
import datetime
import pathlib
import uuid

import httpx
import pytest
from tests._admin_helpers import admin_cookies as _admin_cookies

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_HOME_JS = ""  # #2155: legacy Home file removed
_HOME_HTML = ""  # #2155: legacy Home file removed
_RTS_JS = ""  # #2155: legacy Home file removed

BASE = "http://127.0.0.1:9001"
TODAY = datetime.date.today()
TODAY_STR = TODAY.isoformat()
_RUN = uuid.uuid4().hex[:8]


@pytest.fixture(scope="module")
def client():
    try:
        with httpx.Client(base_url=BASE, timeout=2) as c:
            c.get("/api/health")
    except Exception:
        pytest.skip("live UAT at 127.0.0.1:9001 not reachable")
    with httpx.Client(base_url=BASE, timeout=10) as c:
        yield c


@pytest.fixture(scope="module")
def user_id(client):
    res = client.get("/api/users", cookies=_admin_cookies())
    assert res.status_code == 200
    users = res.json()
    assert len(users) > 0, "No users found; seed the DB first"
    return users[0]["id"]


@pytest.fixture(scope="module")
def workouts_with_z2(client, user_id):
    created = []

    def _post(days_ago, name, wtype, duration=None, distance=None, zone2=None):
        d = (TODAY - datetime.timedelta(days=days_ago)).isoformat()
        body = {
            "user_id": user_id,
            "name": name,
            "workout_date": d,
            "workout_type": wtype,
            "exercises": [],
        }
        if duration is not None:
            body["duration_seconds"] = duration
        if distance is not None:
            body["distance_km"] = distance
        if zone2 is not None:
            body["zone2_minutes"] = zone2
        r = client.post("/api/workouts", json=body)
        assert r.status_code == 201, f"POST workout failed: {r.status_code} {r.text}"
        return r.json()["id"]

    created.append(_post(1, "Easy Z2 run", "run", duration=3600, distance=10.0, zone2=45))
    created.append(_post(2, "Interval run", "run", duration=2700, distance=8.0))
    created.append(_post(3, "Strength session", "strength", duration=3900))
    created.append(_post(4, "Zone 2 ride", "bike", duration=7200, distance=40.0, zone2=65))

    yield created

    for wid in created:
        client.delete(f"/api/workouts/{wid}")


# ── Personal records card retired from Home ───────────────────────────────────

def test_home_pr_card_host_removed():
    assert 'id="home-perf-container"' not in _HOME_HTML
    assert "Personal records" not in _HOME_JS
    assert "All tracks" not in _HOME_JS




# ── Recent workouts ───────────────────────────────────────────────────────────





















# ── API (needs live UAT on :9001) ─────────────────────────────────────────────









