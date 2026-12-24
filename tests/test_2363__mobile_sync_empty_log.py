"""#2363: a session_log with no completed set is rejected and the plan stays planned."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

import pytest
from sqlalchemy.orm import Session

from backend.db import engine
from backend.models import PlannedSession, ProcessedMutation, User, Workout
from backend.services.mobile_sync import _has_completed_set

DAY = date(2026, 12, 24)


def _ex(sets):
    return [{"name": "Back squat", "section_id": 1, "section_title": "Main", "section_format": "straight", "sets": sets}]


def test_helper_counts_done_sets():
    assert not _has_completed_set([])
    assert not _has_completed_set(_ex([{"reps": 5, "kg": 70}]))
    assert _has_completed_set(_ex([{"reps": 5, "done_reps": 5, "done_at": "2026-12-24T01:00:00Z"}]))
    assert _has_completed_set(_ex([{"time_s": 40, "done_time_s": 40}]))  # timed only
    assert _has_completed_set(_ex([{"reps": 12, "done_reps": 12}]))  # bodyweight, no kg


@pytest.fixture
def env(as_user):
    from fastapi.testclient import TestClient
    from backend.main import app

    uid = uuid.uuid4()
    pid = uuid.uuid4()
    with Session(engine) as s:
        s.add(User(id=uid, name=f"t2363-{uid.hex[:8]}"))
        s.commit()
        s.add(PlannedSession(id=pid, user_id=uid, planned_date=DAY, name="Strength A", session_type="strength", status="planned"))
        s.commit()
    as_user(uid)
    yield uid, pid, TestClient(app)
    with Session(engine) as s:
        for m in (ProcessedMutation, PlannedSession, Workout):
            s.query(m).filter(m.user_id == uid).delete()
        s.query(User).filter(User.id == uid).delete()
        s.commit()


def _post(client, pid, exercises):
    op = {"client_mutation_id": str(uuid.uuid4()), "op_type": "session_log",
          "created_at": datetime.now(timezone.utc).isoformat(),
          "payload": {"session_id": str(pid), "name": "Strength A", "date": DAY.isoformat(), "exercises": exercises}}
    return client.post("/api/mobile/sync", json={"ops": [op]})


def test_empty_log_rejected_and_plan_unchanged(env):
    uid, pid, client = env
    r = _post(client, pid, _ex([{"reps": 5, "kg": 70}]))
    assert r.status_code == 200, r.text
    row = r.json()["ops"][0]
    assert row["status"] == "invalid" and "No completed set" in row["error"]
    with Session(engine) as s:
        assert s.get(PlannedSession, pid).status == "planned"
        assert s.query(Workout).filter(Workout.user_id == uid).count() == 0


def test_log_with_done_set_is_accepted(env):
    uid, pid, client = env
    r = _post(client, pid, _ex([{"reps": 5, "kg": 70, "done_reps": 5, "done_kg": 70, "done_at": "2026-12-24T01:00:00Z"}]))
    assert r.status_code == 200, r.text
    with Session(engine) as s:
        assert s.get(PlannedSession, pid).status == "done_manual"
