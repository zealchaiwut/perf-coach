"""#2354 AC: merge counts the run once and hides (not deletes) the other; undo restores exact totals."""
from datetime import date

from sqlalchemy import text

from backend.db import engine
from backend.services.training_load import daily_tss_series
from tests.test_2354__dedupe_fixtures import add_run, client, test_user, totals  # noqa: F401

D = date(2025, 12, 14)


def _snapshot_rows(uid):
    with engine.connect() as c:
        return c.execute(text("SELECT id,tss,distance_km,duration_seconds,source,strava_activity_pk,stryd_activity_pk,hidden_at,remarks "
                              "FROM workouts WHERE user_id=:u ORDER BY id"), {"u": uid}).fetchall()


def test_merge_counts_once_and_undo_restores_exactly(client, test_user):
    a = add_run(test_user, D, source="strava", km=10.0, secs=3000, tss=212, avg_hr=150)
    b = add_run(test_user, D, source="stryd", km=10.2, secs=3020, tss=167, avg_power=250)
    original_rows = _snapshot_rows(test_user)
    assert totals(test_user)[0] == 379
    assert dict(daily_tss_series(str(test_user), D, D))[D] == 379

    r = client.post("/api/duplicates/merge", json={"a_id": str(a), "b_id": str(b)})
    assert r.status_code == 200
    merge_id = r.json()["merge_id"]
    assert totals(test_user)[1] == 1
    assert totals(test_user)[0] in (212, 167)               # counted once
    assert dict(daily_tss_series(str(test_user), D, D))[D] == totals(test_user)[0]
    with engine.connect() as c:                              # hidden, not deleted
        assert c.execute(text("SELECT count(*) FROM workouts WHERE user_id=:u"), {"u": test_user}).scalar() == 2
    kept = client.get(f"/api/workouts?from={D}&to={D}").json()
    assert len(kept) == 1 and kept[0].get("avg_hr") == 150     # best data from both

    assert client.post("/api/duplicates/undo", json={"merge_id": merge_id}).status_code == 200
    assert totals(test_user)[0] == 379 and totals(test_user)[1] == 2
    assert _snapshot_rows(test_user) == original_rows
    assert client.post("/api/duplicates/undo", json={"merge_id": merge_id}).status_code == 409


def test_merge_moves_children_and_undo_moves_them_back(client, test_user):
    a = add_run(test_user, D, source="strava", km=10.0, secs=3000, tss=100)
    b = add_run(test_user, D, source="stryd", km=10.0, secs=3000, tss=100)
    with engine.begin() as c:
        for w in (b,):
            c.execute(text("INSERT INTO workout_splits (workout_id, split_index, distance_km, duration_seconds) VALUES (:w,1,1.0,300)"), {"w": w})
    mid = client.post("/api/duplicates/merge", json={"a_id": str(a), "b_id": str(b)}).json()["merge_id"]
    with engine.connect() as c:
        owners = {r[0] for r in c.execute(text("SELECT workout_id FROM workout_splits WHERE workout_id IN (:a,:b)"), {"a": a, "b": b})}
    assert len(owners) == 1
    client.post("/api/duplicates/undo", json={"merge_id": mid})
    with engine.connect() as c:
        assert c.execute(text("SELECT workout_id FROM workout_splits WHERE workout_id=:b"), {"b": b}).scalar() == b
