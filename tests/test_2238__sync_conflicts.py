"""#2238 conflict rules for POST /api/mobile/sync (moved plan, review, check-in)."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import engine
from backend.models import DailyMetric, PlannedSession, ProcessedMutation, User, Workout

DAY = date(2026, 12, 21)
MOVED = date(2026, 12, 22)


@pytest.fixture
def client_uid(as_user):
    from backend.main import app

    uid = uuid.uuid4()
    with Session(engine) as s:
        s.add(User(id=uid, name=f"c2238-{uid.hex[:8]}"))
        s.commit()
    as_user(uid)
    yield TestClient(app), uid
    with Session(engine) as s:
        s.query(ProcessedMutation).filter(ProcessedMutation.user_id == uid).delete()
        s.query(PlannedSession).filter(PlannedSession.user_id == uid).delete()
        s.query(DailyMetric).filter(DailyMetric.user_id == uid).delete()
        s.query(Workout).filter(Workout.user_id == uid).delete()
        s.query(User).filter(User.id == uid).delete()
        s.commit()


def _plan(uid, d=DAY):
    with Session(engine) as s:
        p = PlannedSession(user_id=uid, planned_date=d, session_type="strength", name="Light strength")
        s.add(p)
        s.commit()
        return str(p.id)


def _move(pid, d):
    with Session(engine) as s:
        p = s.get(PlannedSession, uuid.UUID(pid))
        p.planned_date = d
        p.updated_at = datetime.now(timezone.utc)
        s.commit()


def _op(op_type, payload, **kw):
    return {
        "client_mutation_id": str(uuid.uuid4()),
        "op_type": op_type,
        "created_at": kw.pop("created_at", datetime.now(timezone.utc).isoformat()),
        "payload": payload,
        **kw,
    }


# The phone never sends a log without a ticked set (#2363).
DONE = {"name": "Back squat", "section_id": 1, "section_title": "Main", "section_format": "straight",
        "sets": [{"reps": 5, "kg": 70, "done_reps": 5, "done_kg": 70, "done_at": "2026-12-21T01:00:00Z"}]}


def _log(pid, **extra):
    return _op("session_log", {
        "session_id": pid, "name": "Light strength", "date": DAY.isoformat(),
        "planned_date": DAY.isoformat(), "exercises": [DONE], **extra,
    })


def _post(c, op):
    r = c.post("/api/mobile/sync", json={"ops": [op]})
    assert r.status_code == 200, r.text
    return r.json()["ops"][0]


def _workouts(uid):
    with Session(engine) as s:
        return [(w.workout_date, w.name) for w in s.query(Workout).filter(Workout.user_id == uid).all()]


def test_moved_plan_is_conflict_with_both_choices_and_nothing_written(client_uid):
    c, uid = client_uid
    pid = _plan(uid)
    _move(pid, MOVED)
    row = _post(c, _log(pid))
    assert row["status"] == "conflict"
    assert row["reason"] == "plan_moved"
    assert {ch["id"] for ch in row["choices"]} == {"save_unplanned", "count_for_new_date"}
    assert row["plan"]["planned_date"] == MOVED.isoformat()
    assert _workouts(uid) == []


def test_unmoved_plan_applies_normally(client_uid):
    c, uid = client_uid
    pid = _plan(uid)
    assert _post(c, _log(pid))["status"] == "applied"


def test_choice_save_unplanned_logs_on_phone_date_without_linking_plan(client_uid):
    c, uid = client_uid
    pid = _plan(uid)
    _move(pid, MOVED)
    row = _post(c, _log(pid, resolution="save_unplanned"))
    assert row["status"] == "applied"
    assert _workouts(uid) == [(DAY, "Light strength")]
    with Session(engine) as s:
        assert s.get(PlannedSession, uuid.UUID(pid)).matched_workout_id is None


def test_choice_count_for_new_date_links_plan_on_new_date(client_uid):
    c, uid = client_uid
    pid = _plan(uid)
    _move(pid, MOVED)
    row = _post(c, _log(pid, resolution="count_for_new_date"))
    assert row["status"] == "applied"
    assert _workouts(uid) == [(MOVED, "Light strength")]
    with Session(engine) as s:
        assert s.get(PlannedSession, uuid.UUID(pid)).matched_workout_id is not None


def test_deleted_plan_offers_save_unplanned(client_uid):
    c, uid = client_uid
    pid = _plan(uid)
    with Session(engine) as s:
        s.query(PlannedSession).filter(PlannedSession.id == uuid.UUID(pid)).delete()
        s.commit()
    row = _post(c, _log(pid))
    assert row["status"] == "conflict" and row["reason"] == "plan_deleted"
    assert [ch["id"] for ch in row["choices"]] == ["save_unplanned"]
    assert _post(c, _log(pid, resolution="save_unplanned"))["status"] == "applied"


def test_review_web_newer_wins_and_reports_what_was_kept(client_uid):
    c, uid = client_uid
    with Session(engine) as s:
        w = Workout(user_id=uid, workout_date=DAY, name="Run", workout_type="run", run_subtype="easy",
                    session_effort=3, updated_at=datetime.now(timezone.utc))
        s.add(w)
        s.commit()
        wid = str(w.id)
    old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    row = _post(c, _op("review_session", {"workout_id": wid, "run_subtype": "interval", "rpe": 8},
                       created_at=old))
    assert row["status"] == "applied"
    res = row["result"]
    assert res["applied"] is False and res["reason"] == "web_newer"
    assert res["kept"]["run_subtype"] == "easy" and res["kept"]["session_effort"] == 3
    with Session(engine) as s:
        assert s.get(Workout, uuid.UUID(wid)).run_subtype == "easy"


def test_review_phone_newer_applies(client_uid):
    c, uid = client_uid
    with Session(engine) as s:
        w = Workout(user_id=uid, workout_date=DAY, name="Run", workout_type="run", run_subtype="easy",
                    updated_at=datetime.now(timezone.utc) - timedelta(hours=2))
        s.add(w)
        s.commit()
        wid = str(w.id)
    row = _post(c, _op("review_session", {"workout_id": wid, "run_subtype": "interval", "rpe": 7}))
    assert row["result"]["run_subtype"] == "interval"


def test_check_in_field_by_field_last_write_wins_and_reported(client_uid):
    c, uid = client_uid
    web_time = datetime.now(timezone.utc) - timedelta(hours=1)
    with Session(engine) as s:
        s.add(DailyMetric(user_id=uid, metric_date=DAY, resting_hr=50, energy=2, mood=3, updated_at=web_time))
        s.commit()
    # phone saw rhr=48, energy=2 earlier; wrote after the web edit
    row = _post(c, _op("check_in", {
        "date": DAY.isoformat(), "resting_hr": 55, "energy": 4,
        "base": {"resting_hr": 48, "energy": 2},
    }))
    r = row["result"]
    assert row["status"] == "applied"
    assert [o["field"] for o in r["overwritten"]] == ["resting_hr"]  # web changed it, phone newer wins
    with Session(engine) as s:
        m = s.query(DailyMetric).filter_by(user_id=uid, metric_date=DAY).one()
        assert (m.resting_hr, m.energy, m.mood) == (55, 4, 3)


def test_check_in_web_newer_keeps_web_field_and_reports(client_uid):
    c, uid = client_uid
    with Session(engine) as s:
        s.add(DailyMetric(user_id=uid, metric_date=DAY, resting_hr=50, energy=2,
                          updated_at=datetime.now(timezone.utc)))
        s.commit()
    old = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
    row = _post(c, _op("check_in", {
        "date": DAY.isoformat(), "resting_hr": 55, "energy": 4,
        "base": {"resting_hr": 48, "energy": 2},
    }, created_at=old))
    r = row["result"]
    assert [k["field"] for k in r["kept"]] == ["resting_hr"]
    with Session(engine) as s:
        m = s.query(DailyMetric).filter_by(user_id=uid, metric_date=DAY).one()
        assert (m.resting_hr, m.energy) == (50, 4)


def test_check_in_without_conflict_applies_all(client_uid):
    c, uid = client_uid
    row = _post(c, _op("check_in", {"date": DAY.isoformat(), "hrv": 70, "mood": 4}))
    assert row["result"]["overwritten"] == [] and row["result"]["kept"] == []


def test_expired_session_gets_401_and_nothing_applied(client_uid):
    """Anonymous sync → 401 (the phone keeps the queue and waits for sign-in)."""
    from backend.auth import resolve_user
    from backend.main import app

    _c, uid = client_uid
    app.dependency_overrides.pop(resolve_user, None)
    r = TestClient(app).post("/api/mobile/sync", json={"ops": [_op("weigh_in", {"kg": 70})]})
    assert r.status_code == 401
