"""#2357 (BB-4) saved records, history records, merge update, comparison. DB tests use a throwaway test user only."""
import uuid
from datetime import date, timedelta

import pytest

from backend.services import race_readiness_records as rr
from backend.services import race_warnings as rw


def rec(metrics, result=None):
    return {"metrics": metrics, "result": result}


M = {"fitness": 60.0, "freshness": 10.0, "avg_load_4w": 300.0, "longest_run_km": 30.0, "races_8w_count": 1}


# AC compare: each row about the same or different; summary names the biggest difference, never claims a cause
def test_compare_marks_rows_and_names_biggest_difference():
    b = {**M, "fitness": 52.0, "longest_run_km": 20.0}
    out = rr.compare_records(rec(M), rec(b))
    by = {r["key"]: r for r in out["rows"]}
    assert by["fitness"]["verdict"] == "different" and by["longest_run_km"]["verdict"] == "different"
    assert by["freshness"]["verdict"] == "about the same" and by["races_8w_count"]["verdict"] == "about the same"
    assert out["biggest"] == "Longest run" and "longest run" in out["summary"]


def test_compare_summary_never_claims_a_cause():
    out = rr.compare_records(rec(M), rec({**M, "freshness": -5.0}))
    low = out["summary"].lower()
    for bad in ("because", "caused", "due to", "reason", "led to", "result of"):
        assert bad not in low
    assert "difference on record" in low


def test_compare_identical_records_say_about_the_same():
    out = rr.compare_records(rec(M), rec(dict(M)))
    assert out["biggest"] is None and "about the same" in out["summary"]
    assert all(r["verdict"] in ("about the same", None) for r in out["rows"])


def test_compare_missing_values_are_not_marked():
    out = rr.compare_records(rec({**M, "fitness": None}), rec(M))
    assert {r["key"]: r for r in out["rows"]}["fitness"]["verdict"] is None


def test_compare_includes_heart_rate_and_temperature_from_results():
    a = rec(M, {"avg_hr": 160, "temperature_c": 24.0})
    b = rec(M, {"avg_hr": 150, "temperature_c": 25.0})
    by = {r["key"]: r for r in rr.compare_records(a, b)["rows"]}
    assert by["avg_hr"]["verdict"] == "different" and by["temperature_c"]["verdict"] == "about the same"


# AC compare default: same race name last year, else last race of a similar distance
def _r(i, d, name, km=21.1, actual=7000):
    return {"id": f"r{i}", "name": name, "race_date": d, "distance_km": km, "actual_time_seconds": actual, "priority": "A", "planned_rpe": None}


def test_default_is_same_name_last_year():
    races = [_r(1, date(2025, 8, 10), "Bangsaen21 2025"), _r(2, date(2026, 1, 5), "Other half", actual=7100)]
    me = _r(3, date(2026, 8, 9), "Bangsaen21 2026", actual=None)
    assert rr.default_comparison_race(races, me)["id"] == "r1"


def test_default_falls_back_to_last_similar_distance():
    races = [_r(1, date(2025, 8, 10), "Bangsaen21 2025"), _r(2, date(2026, 4, 5), "Other half"), _r(4, date(2026, 5, 5), "Ten k", km=10)]
    me = _r(3, date(2026, 8, 9), "Brand new", actual=None)
    assert rr.default_comparison_race(races, me)["id"] == "r2"
    assert rr.default_comparison_race([], me) is None


# ── Database-backed (real Postgres; skipped when none) ──────────────────────

@pytest.fixture
def db():
    from sqlalchemy import text
    from sqlalchemy.orm import Session
    from backend.db import engine

    try:
        s = Session(engine)
        s.execute(text("select 1 from race_readiness_records limit 1"))
    except Exception:
        pytest.skip("no database with the BB-4 schema")
    yield s
    s.rollback()
    s.close()


@pytest.fixture
def user(db):
    from backend.models import User

    uid = uuid.uuid4()
    db.add(User(id=uid, name=f"t2357-{uid.hex[:8]}"))
    db.flush()
    return uid


def add_race(db, uid, name, d, km, pri="A", **kw):
    from backend.models import Race

    r = Race(user_id=uid, name=name, race_date=d, distance_km=km, priority=pri, **kw)
    db.add(r)
    db.flush()
    return r


def add_run(db, uid, d, km, kind="run", **kw):
    from backend.models import Workout

    w = Workout(user_id=uid, workout_date=d, name="r", workout_type=kind, distance_km=km, duration_seconds=int(km * 360), **kw)
    db.add(w)
    db.flush()
    return w


def add_snap(db, uid, d, ctl, atl, tss=40):
    from backend.models import TrainingLoadSnapshot

    db.add(TrainingLoadSnapshot(user_id=uid, snapshot_date=d, tss_for_day=tss, ctl=ctl, atl=atl, tsb=ctl - atl))


TODAY = date(2027, 3, 1)


def test_db_record_for_a_past_race_is_calculated_later_with_metrics(db, user):
    race = add_race(db, user, "Past half", TODAY - timedelta(days=30), 21.1, "B", status="done", actual_time_seconds=7000)
    add_race(db, user, "Earlier 10k", TODAY - timedelta(days=60), 10, "C")
    add_run(db, user, TODAY - timedelta(days=45), 24.0)
    d = race.race_date - timedelta(days=1)
    add_snap(db, user, d, 55.0, 50.0)
    add_run(db, user, race.race_date - timedelta(days=4), 22.0, duration_seconds=3 * 3600) if False else None
    db.flush()
    rec_ = rr.save_record(db, user, race, TODAY, source=rr.LATER)
    assert rec_.source == "calculated_later" and rec_.as_of == d
    m = rec_.metrics
    assert m["fitness"] == 55.0 and m["freshness"] == 5.0 and m["longest_run_km"] == 24.0 and m["races_8w_count"] == 1
    assert [c["key"] for c in rec_.checks] == ["fitness", "freshness", "long_runs", "races_nearby", "weather"]


def test_db_result_has_hr_and_temperature_from_activity_else_user_field(db, user):
    w = add_run(db, user, TODAY - timedelta(days=10), 21.1, "race", avg_hr=165, temperature_c=27.5)
    race = add_race(db, user, "R", w.workout_date, 21.1, "A", status="done", actual_time_seconds=7000, workout_id=w.id)
    res = rr.result_for(db, race)
    assert res["avg_hr"] == 165 and res["temperature_c"] == 27.5 and res["temperature_source"] == "activity"
    w.temperature_c = None
    race.result_temperature_c = 30.0
    res = rr.result_for(db, race)
    assert res["temperature_c"] == 30.0 and res["temperature_source"] == "user"
    race.result_temperature_c = None
    assert rr.result_for(db, race)["temperature_c"] is None


def test_db_live_record_is_not_replaced_by_a_history_rebuild_but_later_ones_are(db, user):
    live = add_race(db, user, "Live", TODAY - timedelta(days=20), 21.1, "B")
    later = add_race(db, user, "Later", TODAY - timedelta(days=40), 21.1, "B")
    add_snap(db, user, live.race_date - timedelta(days=1), 50.0, 45.0)
    add_snap(db, user, later.race_date - timedelta(days=1), 50.0, 45.0)
    rl = rr.save_record(db, user, live, TODAY, source=rr.LIVE)
    rb = rr.save_record(db, user, later, TODAY, source=rr.LATER)
    assert rl.metrics["fitness"] == 50.0 and rb.metrics["fitness"] == 50.0
    # history changes (BB-1 merge of duplicates): snapshots are rebuilt with other values
    from backend.models import TrainingLoadSnapshot

    db.query(TrainingLoadSnapshot).filter(TrainingLoadSnapshot.user_id == user).update({"ctl": 41.0, "tsb": -4.0})
    db.flush()
    n = rr.recalc_later_records(db, user, TODAY)
    db.refresh(rl); db.refresh(rb)
    assert n == 1
    assert rb.metrics["fitness"] == 41.0   # calculated later: updated
    assert rl.metrics["fitness"] == 50.0   # saved live: unchanged
    # a later save_record(source=later) over a live record keeps the live checks
    again = rr.save_record(db, user, live, TODAY, source=rr.LATER)
    assert again.source == "live" and again.metrics["fitness"] == 50.0


def test_db_save_due_records_live_on_the_day_before_and_results_after(db, user):
    race = add_race(db, user, "Tomorrow", TODAY + timedelta(days=1), 10, "B")
    out = rr.save_due_records(db, user, TODAY)
    assert out["live"] == 1
    from backend.models import RaceReadinessRecord

    r = db.query(RaceReadinessRecord).filter(RaceReadinessRecord.race_id == race.id).one()
    assert r.source == "live" and r.result is None
    race.actual_time_seconds, race.status = 3000, "done"
    out = rr.save_due_records(db, user, TODAY + timedelta(days=2))
    db.refresh(r)
    assert out["results"] == 1 and r.result["actual_time_seconds"] == 3000
    assert rr.save_due_records(db, user, TODAY + timedelta(days=2)) == {"live": 0, "calculated_later": 0, "results": 0}


def test_db_duplicates_are_counted_once_in_the_long_run(db, user):
    """A merged duplicate is hidden (hidden_at) so only the kept run counts: BB-1 merge behaviour."""
    from datetime import datetime, timezone
    from backend.services.race_readiness_checks import run_km_rows

    add_run(db, user, TODAY - timedelta(days=5), 30.0)
    dup = add_run(db, user, TODAY - timedelta(days=5), 30.0)
    dup.hidden_at = datetime.now(timezone.utc)
    db.flush()
    rows = run_km_rows(db, user, TODAY - timedelta(days=30), TODAY)
    assert rows == [(TODAY - timedelta(days=5), 30.0)]


def test_db_race_counts_as_long_run_only_when_easy(db, user):
    from backend.services.race_readiness_checks import run_km_rows

    w_easy = add_run(db, user, TODAY - timedelta(days=9), 32.0, "race", session_effort=6)
    add_run(db, user, TODAY - timedelta(days=8), 42.0, "race", session_effort=9)
    add_run(db, user, TODAY - timedelta(days=7), 12.0)
    km = sorted(k for _, k in run_km_rows(db, user, TODAY - timedelta(days=30), TODAY))
    assert km == [12.0, 32.0] and w_easy.id


def test_db_longest_run_counts_planned_runs_and_easy_planned_races(db, user):
    from backend.services.race_readiness_checks import longest_run_in_window

    race = add_race(db, user, "Goal", TODAY + timedelta(days=30), 42.195, "A")
    add_run(db, user, TODAY - timedelta(days=3), 25.0)
    c_easy = add_race(db, user, "Easy C", TODAY + timedelta(days=10), 35.0, "C", planned_rpe=5)
    add_race(db, user, "Hard C", TODAY + timedelta(days=12), 40.0, "C", planned_rpe=8)
    from backend.services import race_warnings as rwm

    races = rwm.load_races(db, user)
    assert longest_run_in_window(db, user, race.race_date, races, TODAY) == 35.0 and c_easy.id


def test_db_compare_default_and_merge_of_2025_duplicates_counts_once(db, user):
    """Bangsaen21 2026 against 2025: the 2025 duplicate run is hidden after a merge and counted once."""
    from datetime import datetime, timezone

    r25 = add_race(db, user, "Bangsaen21 2025", date(2025, 8, 10), 21.1, "A", status="done", actual_time_seconds=7100)
    r26 = add_race(db, user, "Bangsaen21 2026", date(2026, 8, 9), 21.1, "A")
    add_run(db, user, date(2025, 7, 20), 22.0)
    dup = add_run(db, user, date(2025, 7, 20), 22.0)
    dup.hidden_at = datetime.now(timezone.utc)
    add_snap(db, user, date(2025, 8, 9), 48.0, 40.0)
    add_snap(db, user, date(2026, 8, 8), 55.0, 45.0)
    db.flush()
    out = rr.compare(db, user, r26, None, date(2026, 8, 20))
    assert out["other"]["race_id"] == str(r25.id) and out["this"]["race_id"] == str(r26.id)
    assert out["other"]["metrics"]["longest_run_km"] == 22.0
    assert out["other"]["calculated_later"] is True
    assert {r["verdict"] for r in out["rows"]} <= {"about the same", "different", None}
    assert "difference on record" in out["summary"] or "about the same" in out["summary"]


def test_db_compare_other_user_race_is_refused(db, user):
    from backend.models import User

    other = uuid.uuid4()
    db.add(User(id=other, name=f"t2357-{other.hex[:8]}"))
    db.flush()
    mine = add_race(db, user, "Mine", TODAY, 10)
    theirs = add_race(db, other, "Theirs", TODAY, 10)
    assert rr.compare(db, user, mine, str(theirs.id), TODAY) == {"error": "race not found"}


def test_db_warnings_for_user_races_through_load_races(db, user):
    """Bangsaen21 2026 has Bangsaen42 35 days before it: red when it is an A race (the ticket's UAT example, on a test user)."""
    m = add_race(db, user, "Bangsaen42", date(2026, 7, 5), 42.195, "B")
    a = add_race(db, user, "Bangsaen21 2026", date(2026, 8, 9), 21.1, "A")
    races = rw.load_races(db, user)
    got = rw.warnings_for(rw.race_dict(a), races)
    assert [w["rule"] for w in got] == ["marathon_before_a"] and got[0]["days"] == 35 and got[0]["level"] == "red" and m.id
    b = add_race(db, user, "Osaka", date(2027, 2, 21), 42.195, "A")
    for i, d in enumerate((date(2027, 1, 5), date(2027, 1, 20), date(2027, 2, 1))):
        add_race(db, user, f"C{i}", d, 10, "C", planned_rpe=5)
    got = rw.warnings_for(rw.race_dict(b), rw.load_races(db, user))
    assert "many_races" in [w["rule"] for w in got] and next(w for w in got if w["rule"] == "many_races")["level"] == "amber"


def test_db_readiness_block_end_to_end(db, user):
    from backend.services.race_readiness_checks import build_readiness

    add_snap(db, user, TODAY, 50.0, 55.0)
    race = add_race(db, user, "Future", TODAY + timedelta(days=60), 21.1, "B", expected_weather="hot")
    out = build_readiness(db, user, race, TODAY)
    keys = [c["key"] for c in out["checks"]]
    assert keys == ["fitness", "freshness", "long_runs", "races_nearby", "weather"]
    wx = out["checks"][4]
    assert wx["status"] == "watch" and out["verdict"] in ("On the way", "Not ready")
    assert "score" not in out and out["ready_count"] <= out["counted"]
