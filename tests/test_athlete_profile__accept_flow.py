"""#2269 AC: suggestions from races/test efforts, CP source run, Accept flow sets source/date."""
import sys

import pytest
import uuid
from datetime import date

sys.path.insert(0, "tests")
from _athlete_profile_helpers import ensure_tables  # noqa: E402
from test_auth_sync_query_count__2176 import seeded  # noqa: F401,E402

from backend.services.threshold_suggestions import suggest_thresholds


@pytest.fixture(autouse=True)
def _no_backfill(monkeypatch):
    import backend.main as m
    monkeypatch.setattr(m, "_trigger_performance_backfill_background", lambda *a, **k: None)


def _csrf(client):
    client.cookies.set("csrf-token", "t")
    client.headers["X-CSRF-Token"] = "t"


def test_pace_suggested_from_race_effort():
    r = suggest_thresholds({}, [], [{"duration_seconds": 1500, "avg_pace_seconds_per_km": 355.0,
                                     "source": "race"}])
    assert r["threshold_pace_seconds_per_km"]["value"] == 355
    assert r["debug"]["threshold_pace_seconds_per_km"]["source"] == "race"


def test_cp_suggestion_carries_source_run():
    src = {1200: {"date": "2026-12-01", "name": "Tempo"}}
    r = suggest_thresholds({1200: 300.0}, [], None, src)
    assert r["ftp_w"]["value"] == 285
    assert r["debug"]["ftp_w"]["source_run"]["name"] == "Tempo"


def test_accept_sets_source_and_date_and_endpoints(seeded):
    from sqlalchemy.orm import Session
    from backend.models import UserPreferences, Workout, User

    client, eng = seeded
    ensure_tables(eng, "weekly_check_ins", "summary_cache")
    _csrf(client)
    with Session(eng) as s:
        uid = s.query(User).first().id
        s.add(Workout(user_id=uid, workout_date=date(2026, 12, 1), name="Tempo", workout_type="run",
                      duration_seconds=1500, distance_km=4.2, avg_power=300))
        s.commit()
    r = client.get("/api/thresholds/suggestions")
    assert r.status_code == 200
    pending = r.json()["pending"]
    assert pending["ftp_w"]["source_run"]["name"] == "Tempo"
    # nothing changed until Accept
    with Session(eng) as s:
        assert s.query(UserPreferences).count() == 0
    r = client.post("/api/thresholds/suggestions/accept", json={"keys": ["threshold_pace_seconds_per_km"]})
    assert r.status_code == 200, r.text
    with Session(eng) as s:
        p = s.query(UserPreferences).first()
        assert p.threshold_pace_seconds_per_km_source == "user_accepted"
        assert p.threshold_pace_seconds_per_km_updated_at is not None
    assert client.get("/api/thresholds/warnings").status_code == 200


def test_patch_sets_source_and_date(seeded):
    from sqlalchemy.orm import Session
    from backend.models import UserPreferences

    client, eng = seeded
    ensure_tables(eng, "weekly_check_ins", "summary_cache")
    _csrf(client)
    r = client.patch("/api/user-preferences", json={"threshold_pace_seconds_per_km": 360, "threshold_hr": 150})
    assert r.status_code == 200, r.text
    with Session(eng) as s:
        p = s.query(UserPreferences).first()
        assert p.threshold_pace_seconds_per_km_source == "manual"
        assert p.threshold_pace_seconds_per_km_updated_at is not None
        assert p.threshold_hr_source == "manual"
