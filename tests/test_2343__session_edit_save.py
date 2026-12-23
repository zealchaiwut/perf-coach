"""#2343 Saving an edited session works and a zone change leaves no stale values (real DB, throwaway test user)."""
import copy
import uuid
from datetime import date

import pytest

from tests.test_2330__session_type_change import tempo_t1, with_main


def easy_run(minutes=40):
    v = with_main(tempo_t1(), minutes, "easy")
    v.update({"slot": "easy", "variant": "easy", "run_subtype": "easy", "why": "Easy aerobic volume between hard days",
              "target_rpe": 3, "target_tss": 49, "distance_km": 7, "duration_minutes": minutes + 20})
    v.pop("ladder_step", None)
    v["sections"][1]["name"] = "Easy"
    return v


@pytest.fixture
def env(as_user):
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.main import app
    from backend.models import PlannedSession, User

    uid = uuid.uuid4()
    with Session(engine) as db:
        db.add(User(id=uid, name=f"t2343-{uid.hex[:8]}", is_active=True))
        db.commit()
    as_user(uid)
    yield TestClient(app), uid
    with Session(engine) as db:
        db.query(PlannedSession).filter(PlannedSession.user_id == uid).delete()
        db.query(User).filter(User.id == uid).delete()
        db.commit()


def _mk(uid, v2, source="mine", status="planned", name="Easy 60 min", ptype="run", day=date(2026, 12, 23)):
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.models import PlannedSession
    with Session(engine) as db:
        row = PlannedSession(user_id=uid, planned_date=day, session_type=ptype, name=name, structure=v2,
                             session_v2=v2, plan_source=source, status=status)
        db.add(row)
        db.commit()
        return str(row.id)


def test_patch_schema_declares_subtype():
    from backend.main import PlannedSessionPatch, PlannedSessionIn, WorkoutPatch
    assert "session_subtype" in PlannedSessionPatch.model_fields
    assert "session_subtype" in PlannedSessionIn.model_fields
    assert "session_subtype" not in WorkoutPatch.model_fields


@pytest.mark.parametrize("source", ["mine", "draft"])
def test_easy_to_tempo_by_zone(env, source):
    c, uid = env
    pid = _mk(uid, easy_run(), source=source, status="draft" if source == "draft" else "planned")
    edited = with_main(easy_run(), 40, "tempo")  # same stale target_tss / distance_km / section name
    edited["sections"][1]["name"] = "Easy"
    r = c.patch(f"/api/planned-sessions/{pid}", json={"session_v2": edited})
    assert r.status_code == 200, r.text
    b = r.json()
    v2 = b["structure"]
    assert (v2["slot"], v2["variant"]) == ("threshold", "tempo")
    assert v2.get("target_tss") != 49
    assert v2["sections"][1]["name"] == "Tempo"
    assert not b["name"].lower().startswith("easy")
    assert v2["target_rpe"] != 3


def test_patch_with_session_subtype(env):
    c, uid = env
    pid = _mk(uid, easy_run())
    r = c.patch(f"/api/planned-sessions/{pid}", json={"session_v2": easy_run(), "session_subtype": "tempo"})
    assert r.status_code == 200, r.text
    assert r.json()["structure"]["slot"] == "threshold"
    r = c.patch(f"/api/planned-sessions/{pid}", json={"session_subtype": "nope"})
    assert r.status_code == 422


def test_post_classifies_through_owner(env):
    c, uid = env
    r = c.post("/api/planned-sessions", json={"planned_date": "2026-12-24", "session_type": "run",
                                              "session_v2": easy_run(), "session_subtype": "tempo"})
    assert r.status_code == 201, r.text
    assert r.json()["structure"]["slot"] == "threshold"


def test_patch_only_name_and_only_day(env):
    c, uid = env
    pid = _mk(uid, easy_run())
    r = c.patch(f"/api/planned-sessions/{pid}", json={"name": "Morning jog"})
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Morning jog"
    r = c.patch(f"/api/planned-sessions/{pid}", json={"planned_date": "2026-12-25"})
    assert r.status_code == 200, r.text
    assert r.json()["planned_date"] == "2026-12-25"


def test_patch_strength_sets(env):
    c, uid = env
    v2 = {"schema_version": 2, "kind": "strength", "slot": "strength", "variant": "A_lower", "target_rpe": 6,
          "sections": [{"type": "straight", "name": "Squat", "params": {}, "exercises": [
              {"name": "Squat", "sets": [{"reps": 5, "kg": 60}]}]}]}
    pid = _mk(uid, v2, name="Lower (A)", ptype="strength")
    v3 = copy.deepcopy(v2)
    v3["sections"][0]["exercises"][0]["sets"] = [{"reps": 5, "kg": 70}, {"reps": 5, "kg": 70}]
    r = c.patch(f"/api/planned-sessions/{pid}", json={"session_v2": v3})
    assert r.status_code == 200, r.text
    assert len(r.json()["structure"]["sections"][0]["exercises"][0]["sets"]) == 2


def test_reclassify_preview_zone_change(env):
    c, uid = env
    before = easy_run()
    after = with_main(easy_run(), 60, "tempo")
    r = c.post("/api/sessions/reclassify", json={"session": after, "before": before, "name": "Easy 60 min"})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["changed"] and b["type_key"] == "tempo" and b["notice"]
    assert b["session_v2"].get("target_tss") != 49
    assert b["session_v2"]["sections"][1]["name"] == "Tempo"
    assert b["session_v2"].get("distance_km") != 7
    assert not b["name"].lower().startswith("easy")


def test_reclassify_custom_name_kept_and_same_type_unchanged(env):
    c, uid = env
    before = easy_run()
    r = c.post("/api/sessions/reclassify", json={"session": with_main(easy_run(), 60, "tempo"), "before": before,
                                                 "name": "Sunday hills"})
    assert r.json()["name"] == "Sunday hills"
    r = c.post("/api/sessions/reclassify", json={"session": with_main(easy_run(), 50, "easy"), "before": before, "name": "x"})
    assert r.json()["changed"] is False


def test_validate_estimates_from_sections_when_target_tss_dropped(env):
    c, uid = env
    v = with_main(easy_run(), 40, "tempo")
    v.pop("target_tss")
    r = c.post("/api/sessions/validate", json={"session": v})
    assert r.status_code == 200 and r.json()["ok"], r.text
    assert r.json()["tss"] != 49
