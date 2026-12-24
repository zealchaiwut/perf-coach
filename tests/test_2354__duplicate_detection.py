"""#2354 AC: find likely/possible duplicates; Keep both remembered; new syncs use the same rule."""
from datetime import date, datetime, timezone
from types import SimpleNamespace

from tests.test_2354__dedupe_fixtures import add_run, client, test_user  # noqa: F401

D = date(2025, 12, 14)


def test_likely_pair_within_10pct(client, test_user):
    add_run(test_user, D, source="strava", km=10.0, secs=3000, tss=100)
    add_run(test_user, D, source="stryd", km=10.4, secs=3100, tss=112)
    r = client.get("/api/duplicates").json()
    assert len(r["likely"]) == 1 and r["possible"] == []


def test_possible_pair_10_to_30pct(client, test_user):
    add_run(test_user, D, source="strava", km=10.0, secs=3000, tss=100)
    add_run(test_user, D, source="stryd", km=12.0, secs=3600, tss=120)
    r = client.get("/api/duplicates").json()
    assert r["likely"] == [] and len(r["possible"]) == 1


def test_not_a_pair_cases(client, test_user):
    add_run(test_user, D, source="strava", km=10.0, secs=3000, tss=100)
    add_run(test_user, D, source="strava", km=10.0, secs=3000, tss=100)      # same source
    add_run(test_user, D, source="stryd", km=3.0, secs=1000, tss=30)          # >30% apart
    add_run(test_user, date(2025, 12, 15), source="stryd", km=10.0, secs=3000, tss=100)  # other day
    r = client.get("/api/duplicates").json()
    assert r["likely"] == [] and r["possible"] == []


def test_keep_both_is_remembered(client, test_user):
    a = add_run(test_user, D, source="strava", km=10.0, secs=3000, tss=100)
    b = add_run(test_user, D, source="stryd", km=10.1, secs=3010, tss=101)
    assert client.post("/api/duplicates/keep-both", json={"a_id": str(a), "b_id": str(b)}).status_code == 200
    assert client.post("/api/duplicates/keep-both", json={"a_id": str(b), "b_id": str(a)}).status_code == 200
    r = client.get("/api/duplicates").json()
    assert r["likely"] == [] and r["possible"] == []


def test_other_users_run_not_mergeable(client, test_user):
    import uuid
    assert client.post("/api/duplicates/merge", json={"a_id": str(uuid.uuid4()), "b_id": str(uuid.uuid4())}).status_code == 404
    assert client.post("/api/duplicates/merge", json={"a_id": "x", "b_id": "y"}).status_code == 400


def test_reconcile_rule_matches_when_start_times_far_apart():
    from backend.services.reconcile import _find_duplicate_by_shape
    w = SimpleNamespace(workout_date=D, workout_type="run", hidden_at=None, source="strava",
                        strava_activity_pk="x", stryd_activity_pk=None, distance_km=10.0, duration_seconds=3000)
    act = SimpleNamespace(start_time=datetime(2025, 12, 14, 3, 0, tzinfo=timezone.utc), distance_km=10.3, duration_seconds=3050)
    assert _find_duplicate_by_shape(act, "stryd", [w]) is w
    far = SimpleNamespace(start_time=act.start_time, distance_km=5.0, duration_seconds=1500)
    assert _find_duplicate_by_shape(far, "stryd", [w]) is None
    assert _find_duplicate_by_shape(act, "strava", [w]) is None   # same source never matches
