"""#2413 A new session can become any type, and it is saved as that type (pure + TestClient, no live HTTP)."""
import copy

import pytest

from backend.services import session_type as stp
from backend.services import session_starter
from backend.services.session_schema import run_content_errors, validate_session
from tests.test_2330__session_type_change import STATE, TH, tempo_t1

CTX = {"thresholds": TH, "zones": None, "goal_pace": None}
ALL = list(stp.TYPES)


def _empty(kind):
    return {"schema_version": 2, "kind": kind, "sections": [{"type": "straight", "name": "Main", "exercises": []}]}


def _strength_with_content():
    v = _empty("strength")
    v["notes"] = "keep me"
    v["sections"] = [{"type": "straight", "name": "A", "exercises": [{"name": "Squat", "sets": [{"reps": 5}]}]},
                     {"type": "straight", "name": "B", "exercises": [{"name": "Lunge", "sets": [{"reps": 8}]}]}]
    return v


@pytest.mark.parametrize("src", ["run", "strength", "plyo", "mobility"])
@pytest.mark.parametrize("new_type", ALL)
def test_every_kind_to_every_kind_empty_and_with_content(src, new_type):
    """AC: any type to any other; run and strength sections never mix."""
    base = {"run": tempo_t1(), "strength": _strength_with_content(), "plyo": _empty("plyo"),
            "mobility": _empty("mobility")}[src]
    res = stp.change_type(base, None, new_type, ladder_state=STATE, ctx=CTX)
    out = res["session_v2"]
    assert out["kind"] == stp.TYPES[new_type][0]
    assert not run_content_errors(out)
    assert not validate_session(out)
    assert out["slot"] == stp.TYPES[new_type][1]  # a ladder type may take the current step's variant


def test_empty_session_changes_at_once_content_asks_first():
    res = stp.change_type(_empty("mobility"), None, "long", ctx=CTX)
    assert res["confirm"] is None
    res = stp.change_type(_strength_with_content(), None, "easy", ctx=CTX)
    assert res["confirm"]["title"] == "Change to Easy?"
    assert "2 strength sections" in res["confirm"]["body"]
    assert (res["confirm"]["yes"], res["confirm"]["no"]) == ("Change type", "Keep")


def test_notes_kept_and_typed_name_kept_auto_name_follows():
    res = stp.change_type(_strength_with_content(), "Friday legs", "easy", ctx=CTX)
    assert res["name"] == "Friday legs" and res["session_v2"]["notes"] == "keep me"
    res = stp.change_type(tempo_t1(), "20 min tempo", "A_lower", ctx=CTX)
    assert res["name"] == "Lower (A)"


def test_input_not_mutated_and_no_cannot_change_text():
    v = _strength_with_content()
    before = copy.deepcopy(v)
    res = stp.change_type(v, None, "long", ctx=CTX)
    assert v == before
    assert "cannot change" not in repr(res)


def test_done_session_keeps_kind_and_list_is_limited():
    with pytest.raises(ValueError):
        stp.change_type(tempo_t1(), None, "A_lower", ctx=CTX, done=True)
    assert stp.change_type(tempo_t1(), None, "easy", ctx=CTX, done=True)["session_v2"]["kind"] == "run"
    assert [g["group"] for g in stp.type_options(done_kind="run")] == ["Run"]
    assert [g["group"] for g in stp.type_options(done_kind="strength")] == ["Strength", "Plyo"]


def test_type_options_only_strength():
    assert [g["group"] for g in stp.type_options(only="strength")] == ["Strength"]
    assert [g["group"] for g in stp.type_options()] == ["Run", "Strength", "Plyo", "Mobility"]


def test_starter_sizes():
    long_ = stp.change_type({"kind": "mobility", "sections": []}, None, "long", ctx=CTX, starter={})["session_v2"]
    assert long_["duration_minutes"] == 60 and long_["slot"] == "long"
    easy = stp.change_type({"kind": "mobility", "sections": []}, None, "easy", ctx=CTX, starter={})["session_v2"]
    assert easy["duration_minutes"] == 30
    hist = {"recent_longest": 100.0, "usual_easy": 45}
    long_h = stp.change_type({"kind": "mobility", "sections": []}, None, "long", ctx=CTX, starter=hist)["session_v2"]
    assert long_h["duration_minutes"] == 110  # recent longest + 10 %
    easy_h = stp.change_type({"kind": "mobility", "sections": []}, None, "recovery", ctx=CTX, starter=hist)["session_v2"]
    assert easy_h["duration_minutes"] == 45
    assert session_starter.starter_sections("strength", "A_lower", CTX, None)[0]["exercises"] == []


def test_session_type_follows_kind():
    assert stp.session_type_for({"kind": "run"}, "strength") == "run"
    assert stp.session_type_for({"kind": "strength"}, "mobility") == "strength"
    assert stp.session_type_for({"kind": "mobility"}, "strength") == "mobility"
    assert stp.session_type_for({"kind": "run"}, "race") == "race"
    assert stp.session_type_for(None, "strength") == "strength"


# ── API: needs a database ──────────────────────────────────────────────────────

def test_save_new_long_stored_as_run(monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session
    from backend import main
    from backend.models import PlannedSession, User

    with Session(main.engine) as db:
        u = User(name="t2413_" + __import__("uuid").uuid4().hex[:6], is_active=True)
        db.add(u); db.commit(); db.refresh(u)
        uid = u.id
    main.app.dependency_overrides[main.resolve_user] = lambda: _U(uid)
    try:
        c = TestClient(main.app)
        long_ = stp.change_type({"kind": "mobility", "sections": []}, None, "long", ctx=CTX, starter={})["session_v2"]
        r = c.post("/api/planned-sessions", json={"planned_date": "2030-03-08", "session_type": "strength",
                                                   "name": "Long", "session_v2": long_})
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["session_type"] == "run" and body["structure"]["kind"] == "run"
        assert body["structure"]["slot"] == "long"
        pid = body["id"]
        # PATCH with a wrong session_type is corrected too
        r = c.patch(f"/api/planned-sessions/{pid}", json={"session_type": "mobility", "session_v2": long_})
        assert r.status_code == 200, r.text
        assert r.json()["session_type"] == "run"
        # bulk
        r = c.post("/api/planned-sessions/bulk", json=[{"planned_date": "2030-03-09", "session_type": "strength",
                                                         "name": "x", "session_v2": long_}])
        assert r.status_code == 201 and r.json()[0]["session_type"] == "run"
        # context: new session has no kind, no sections
        r = c.get("/api/plan/revamp-planned-editor/context?planned_date=2030-03-08")
        assert r.status_code == 200
        j = r.json()
        assert j["session_v2"] is None and j["session_type"] is None
        assert j["starter"] is not None
        # types list for + Add strength
        r = c.get("/api/sessions/types?only=strength")
        assert [g["group"] for g in r.json()["groups"]] == ["Strength"]
    finally:
        main.app.dependency_overrides.pop(main.resolve_user, None)
        with Session(main.engine) as db:
            db.query(PlannedSession).filter(PlannedSession.user_id == uid).delete()
            db.query(User).filter(User.id == uid).delete()
            db.commit()


class _U:
    def __init__(self, uid):
        self.id = uid
        self.is_admin = False
        self.is_active = True
        self.name = "t"
