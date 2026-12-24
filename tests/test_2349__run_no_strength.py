"""#2349 Strength content cannot enter a run (API refuses it); existing planned runs are cleaned, never deleted."""
import copy
import uuid
from datetime import date

import pytest

from backend.services import run_derive as rd
from backend.services import session_schema as ss


def run_v2(**extra):
    v = {"schema_version": 2, "kind": "run", "sections": [
        {"type": "warmup", "kind": "warmup", "zone": "easy", "params": {"minutes": 10}},
        {"type": "run_main", "kind": "main", "zone": "easy", "params": {"minutes": 40}}]}
    v.update(extra)
    return v


STRENGTH_WARMUP = {"type": "warmup", "name": "Warm-up", "params": {"minutes": 8},
                   "exercises": [{"name": "Arm circles + band pull-apart", "sets": [{"reps": 15}]}]}


def test_run_with_exercises_is_refused():
    v = run_v2()
    v["sections"][0]["exercises"] = [{"name": "Squat", "sets": [{"reps": 5}]}]
    errs = ss.run_content_errors(v)
    assert errs and errs[0]["path"] == "sections[0].exercises" and "strength" in errs[0]["message"]


def test_run_with_strength_section_type_is_refused():
    v = run_v2()
    v["sections"].append({"type": "straight", "name": "Straight sets", "params": {}, "exercises": []})
    assert ss.run_content_errors(v)[0]["path"] == "sections[2].type"


def test_clean_run_and_strength_sessions_pass():
    assert ss.run_content_errors(run_v2()) == []
    s = {"schema_version": 2, "kind": "strength", "sections": [copy.deepcopy(STRENGTH_WARMUP)]}
    assert ss.run_content_errors(s) == []  # changing a session from strength to run is not affected here


def test_strip_keeps_minutes_and_lists_the_rest():
    v = run_v2()
    v["sections"][0] = copy.deepcopy(STRENGTH_WARMUP)
    v["sections"].append({"type": "straight", "name": "Squats", "params": {}, "exercises": [{"name": "Squat"}]})
    new, left = rd.strip_strength_from_run(v)
    assert new["sections"][0]["kind"] == "warmup" and new["sections"][0]["params"] == {"minutes": 8}
    assert "exercises" not in new["sections"][0]
    assert len(new["sections"]) == 3 and left == ["sections[2] Squats"]
    again, _ = rd.strip_strength_from_run(new)
    assert again == new  # idempotent


def test_strip_ignores_strength_sessions():
    s = {"schema_version": 2, "kind": "strength", "sections": [copy.deepcopy(STRENGTH_WARMUP)]}
    assert rd.strip_strength_from_run(s) == (s, [])


@pytest.fixture
def env(as_user):
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.main import app
    from backend.models import PlannedSession, User

    uid = uuid.uuid4()
    with Session(engine) as db:
        db.add(User(id=uid, name=f"t2349-{uid.hex[:8]}", is_active=True))
        db.commit()
    as_user(uid)
    yield TestClient(app), uid
    with Session(engine) as db:
        db.query(PlannedSession).filter(PlannedSession.user_id == uid).delete()
        db.query(User).filter(User.id == uid).delete()
        db.commit()


def test_validate_endpoint_refuses_run_exercises(env):
    c, _ = env
    v = run_v2()
    v["sections"][0]["exercises"] = [{"name": "Squat", "sets": [{"reps": 5}]}]
    r = c.post("/api/sessions/validate", json={"session": v}).json()
    assert r["ok"] is False and "strength" in r["errors"][0]["message"] and r["errors"][0]["line"] >= 1


def test_save_endpoint_refuses_run_exercises_then_accepts_clean(env):
    c, _ = env
    bad = run_v2()
    bad["sections"][0]["exercises"] = [{"name": "Squat", "sets": [{"reps": 5}]}]
    body = {"planned_date": "2026-12-28", "session_type": "run", "name": "Long run", "session_v2": bad}
    r = c.post("/api/planned-sessions", json=body)
    assert r.status_code == 422 and "strength" in str(r.json())
    body["session_v2"] = run_v2()
    r = c.post("/api/planned-sessions", json=body)
    assert r.status_code == 201
    pid = r.json()["id"]
    r = c.patch(f"/api/planned-sessions/{pid}", json={"session_v2": bad})
    assert r.status_code == 422


def test_strength_to_run_change_type_is_not_blocked(env):
    c, _ = env
    s = {"schema_version": 2, "kind": "strength", "sections": [copy.deepcopy(STRENGTH_WARMUP)]}
    r = c.post("/api/sessions/validate", json={"session": s}).json()
    assert r["ok"] is True


def test_clean_planned_runs_on_real_rows_keeps_minutes_lists_the_rest(env):
    """The migration's worker on a real DB (throwaway test user): warm-up becomes the run kind, the rest is listed."""
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.models import PlannedSession

    _, uid = env
    v = run_v2()
    v["sections"][0] = copy.deepcopy(STRENGTH_WARMUP)
    v["sections"].append({"type": "straight", "name": "Squats", "params": {}, "exercises": [{"name": "Squat"}]})
    with Session(engine) as db:
        row = PlannedSession(user_id=uid, planned_date=date(2026, 12, 29), session_type="run", name="Long", structure=v,
                             session_v2=v, plan_source="mine", status="planned")
        db.add(row)
        db.commit()
        rid = row.id
    with Session(engine) as db:
        rep = rd.clean_planned_runs(db)
        db.commit()
        mine = [x for x in rep["left_over"] if x["id"] == str(rid)]
        assert rep["cleaned"] >= 1 and mine and mine[0]["sections"] == ["sections[2] Squats"]
        got = db.get(PlannedSession, rid)
        assert got.session_v2["sections"][0]["kind"] == "warmup" and got.session_v2["sections"][0]["params"] == {"minutes": 8}
        assert "exercises" not in got.session_v2["sections"][0]
        assert len(got.session_v2["sections"]) == 3  # nothing deleted
        assert rd.clean_planned_runs(db)["cleaned"] == 0  # idempotent
