"""#2334 endpoints: options on /api/week-draft(+/preview), 422 refusals with a plain reason, options stored with the
week, priority add / undo, and the ladder-state plan status. TestClient, in-memory SQLite, no live HTTP."""
import uuid
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.auth import resolve_user
from backend.main import app
from backend.models import PlannedSession, User, WeekDraftOptions
from backend.routers import v3_season
from backend.services import draft_session_options as dso, ladder_state as ls, session_priority as sp
from backend.services import week_draft as wd
from tests._sqlite_seed__2128 import make_engine

WS = date(2026, 12, 21)
UID = uuid.uuid4()


@pytest.fixture()
def env(monkeypatch):
    eng = make_engine()
    with Session(eng) as db:
        db.add(User(id=UID, name="t2334e", is_active=True))
        db.commit()
    monkeypatch.setattr(v3_season, "engine", eng)
    monkeypatch.setattr(wd, "week_from_applied", lambda *a, **k: {"phase": "build", "training_tss": 400, "target_tss": 400})
    monkeypatch.setattr(wd, "plan_from_user", lambda *a, **k: {"weeks": []})
    app.dependency_overrides[resolve_user] = lambda: SimpleNamespace(id=UID, is_active=True, is_admin=False)
    yield TestClient(app), eng
    app.dependency_overrides.pop(resolve_user, None)


def test_preview_without_options_equals_quick_draft(env):
    c, _ = env
    a = c.post("/api/week-draft/preview", json={"week": "2026-12-21"}).json()
    b = c.post("/api/week-draft/preview", json={"week": "2026-12-21", "options": {}}).json()
    assert a["sessions"] == b["sessions"] and a["options"] is None


def test_preview_with_options_applies_them(env):
    c, _ = env
    r = c.post("/api/week-draft/preview", json={"week": "2026-12-21", "options": {"strength_sessions": 0, "plyo": False}})
    assert r.status_code == 200
    body = r.json()
    assert body["options"] == {"strength_sessions": 0, "plyo": False}
    assert not any(s["session_type"] in ("strength", "plyo") for s in body["sessions"])


def test_preview_never_stores_options_or_changes_settings(env):
    c, eng = env
    c.post("/api/week-draft/preview", json={"week": "2026-12-21", "options": {"hours": 5}})
    with Session(eng) as db:
        assert db.query(WeekDraftOptions).count() == 0


@pytest.mark.parametrize("opts,field", [({"run_count": 9}, "run_count"), ({"quality": ["tempo"]}, "quality"),
                                        ({"hours": 0}, "hours"), ({"bogus": 1}, "bogus"),
                                        ({"run_count": 5, "days": ["run", "rest", "rest", "rest", "rest", "rest", "long"]}, "run_count")])
def test_refusals_are_422_with_field_and_plain_reason(env, opts, field):
    c, _ = env
    for url in ("/api/week-draft/preview", "/api/week-draft"):
        r = c.post(url, json={"week": "2026-12-21", "options": opts})
        assert r.status_code == 422, (url, r.text)
        d = r.json()["detail"]
        assert d["field"] == field and d["reason"]


def test_apply_stores_the_options_with_the_week_and_defaults_report_them(env):
    c, eng = env
    r = c.post("/api/week-draft", json={"week": "2026-12-21", "options": {"strength_sessions": 1, "strides": True}})
    assert r.status_code == 200 and r.json()["applied"]
    with Session(eng) as db:
        assert dso.load(db, UID, WS) == {"strength_sessions": 1, "strides": True}
        assert db.query(PlannedSession).count() > 0
    # a quick draft afterwards clears the stored options (the week was drafted without any)
    c.post("/api/week-draft", json={"week": "2026-12-21"})
    with Session(eng) as db:
        assert dso.load(db, UID, WS) is None


def test_refused_apply_writes_nothing(env):
    c, eng = env
    c.post("/api/week-draft", json={"week": "2026-12-21", "options": {"run_count": 99}})
    with Session(eng) as db:
        assert db.query(PlannedSession).count() == 0 and db.query(WeekDraftOptions).count() == 0


def test_defaults_endpoint_shape(env, monkeypatch):
    c, _ = env
    monkeypatch.setattr("backend.services.athlete_profile.athlete_profile", lambda *a, **k: {
        "thresholds": {"threshold_pace": {"value": 360}, "cp": {"value": 297}}, "zones": None,
        "goal_pace": {"pace_s_per_km": 384}, "history": {"longest_run_4w": {"minutes": 100}}})
    r = c.get("/api/week-draft/defaults", params={"week": "2026-12-21"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert len(d["days"]) == 7 and set(d["days"]) <= set(dso.DAY_VALUES)
    assert d["max_quality"] == 2 and 3 <= d["run_count"] <= 6
    assert [l["slot"] for l in d["ladders"]] == ["threshold", "intervals", "race_pace"]
    r1 = next(s for l in d["ladders"] for s in l["steps"] if s["id"] == "R1")
    assert "/km" in r1["at"] and r1["minutes"]
    lg = d["long"]
    assert lg["shorter"] <= lg["suggested"] <= lg["longest"]
    assert d["stored_options"] is None


def test_defaults_report_stored_options(env, monkeypatch):
    c, _ = env
    c.post("/api/week-draft", json={"week": "2026-12-21", "options": {"plyo": False}})
    d = c.get("/api/week-draft/defaults", params={"week": "2026-12-21"}).json()
    assert d["stored_options"] == {"plyo": False}


# ── priority endpoints ──────────────────────────────────────────────────────
def test_add_next_draft_then_draft_uses_it_and_undo(env):
    c, eng = env
    r = c.post("/api/plan/session-priority", json={"slot": "race_pace", "step": "R1"})
    assert r.status_code == 200 and r.json()["priority"] == {"slot": "race_pace", "step": "R1", "target_week": None}
    p = c.post("/api/week-draft/preview", json={"week": "2026-12-21"}).json()
    assert p["priority"]["step"] == "R1"
    assert any((s["structure"] or {}).get("ladder_step") == "R1" for s in p["sessions"])
    assert c.delete("/api/plan/session-priority").json() == {"cleared": True}
    p2 = c.post("/api/week-draft/preview", json={"week": "2026-12-21"}).json()
    assert p2["priority"] is None
    assert not any((s["structure"] or {}).get("ladder_step") == "R1" for s in p2["sessions"])


def test_monday_auto_draft_respects_priority(env):
    c, eng = env
    c.post("/api/plan/session-priority", json={"slot": "race_pace", "step": "R1"})
    with Session(eng) as db:
        assert wd.ensure_week_drafted(db, UID, WS) is True
        db.commit()
        names = [r.session_v2.get("ladder_step") for r in db.query(PlannedSession).all() if isinstance(r.session_v2, dict)]
        assert "R1" in names


def test_apply_ends_priority_once_kept_and_discard_brings_it_back(env):
    c, eng = env
    c.post("/api/plan/session-priority", json={"slot": "race_pace", "step": "R1"})
    c.post("/api/week-draft", json={"week": "2026-12-21"})
    with Session(eng) as db:
        wd.discard_week_drafts(db, UID, WS)
        db.commit()
        assert sp.get_priority(db, UID) is not None  # discarding keeps it
    c.post("/api/week-draft", json={"week": "2026-12-21"})
    with Session(eng) as db:
        r1 = next(r for r in db.query(PlannedSession).all() if (r.session_v2 or {}).get("ladder_step") == "R1")
        r1.plan_source, r1.status = "mine", "planned"  # the athlete keeps it
        db.commit()
    c.post("/api/week-draft", json={"week": "2026-12-21"})
    with Session(eng) as db:
        assert sp.get_priority(db, UID) is None


def test_add_validates_slot_and_step(env):
    c, _ = env
    assert c.post("/api/plan/session-priority", json={"slot": "tempo", "step": "R1"}).status_code == 422
    assert c.post("/api/plan/session-priority", json={"slot": "race_pace", "step": "T1"}).status_code == 422


def test_add_for_a_week_in_a_non_quality_phase_is_409_with_reason_and_offer(env, monkeypatch):
    c, eng = env
    monkeypatch.setattr(wd, "week_from_applied", lambda *a, **k: {"phase": "taper", "training_tss": 200, "target_tss": 200})
    r = c.post("/api/plan/session-priority", json={"slot": "race_pace", "step": "R1", "week": "2026-12-21"})
    assert r.status_code == 409
    assert r.json()["offer"] == "next_draft" and r.json()["reason"] and r.json()["proposed"] is False
    with Session(eng) as db:
        assert sp.get_priority(db, UID) is None


def test_add_for_this_week_proposes_a_draft(env):
    c, eng = env
    r = c.post("/api/plan/session-priority", json={"slot": "race_pace", "step": "R1", "week": "2026-12-21"})
    assert r.status_code == 200 and r.json()["proposed"] is True
    with Session(eng) as db:
        rows = [x for x in db.query(PlannedSession).all() if (x.session_v2 or {}).get("ladder_step") == "R1"]
        assert len(rows) == 1 and rows[0].plan_source == "draft"


# ── ladder-state plan status ────────────────────────────────────────────────
def test_plan_status_in_plan_priority_none(monkeypatch):
    planned = {"date": "2026-12-24", "date_label": "Thu 24 Dec", "state": "planned"}
    assert ls.plan_status(None, None, WS, "threshold", planned, None) == {
        "status": "in_plan", "date": "2026-12-24", "date_label": "Thu 24 Dec", "week_start": "2026-12-21", "state": "planned",
        "can_add": False, "suggested_from": None}
    pr = SimpleNamespace(slot="race_pace", step="R1", target_week=None)
    got = ls.plan_status(None, None, WS, "race_pace", None, pr)
    assert got["status"] == "priority" and got["step"] == "R1" and got["can_add"] is False
    monkeypatch.setattr("backend.services.v3_load_plan.plan_from_user", lambda *a, **k: {"weeks": []})
    assert ls.plan_status(SimpleNamespace(rollback=lambda: None), None, WS, "intervals", None, pr)["status"] == "none"  # other slot's priority


def test_plan_status_none_offers_add_with_suggested_from(monkeypatch):
    monkeypatch.setattr("backend.services.v3_load_plan.plan_from_user", lambda *a, **k: {"weeks": [
        {"week_start": date(2026, 12, 21), "phase": "recovery"}, {"week_start": date(2027, 1, 4), "phase": "build"}]})
    got = ls.plan_status(SimpleNamespace(rollback=lambda: None), None, date(2026, 12, 23), "race_pace", None, None)
    assert got == {"status": "none", "can_add": True, "suggested_from": "2027-01-04"}


def test_plan_status_suggested_from_none_when_phase_owner_has_none(monkeypatch):
    monkeypatch.setattr("backend.services.v3_load_plan.plan_from_user", lambda *a, **k: {"weeks": []})
    assert ls.plan_status(SimpleNamespace(rollback=lambda: None), None, WS, "race_pace", None, None)["suggested_from"] is None


def test_payload_has_no_waiting_or_not_in_plan_phrases(env):
    c, eng = env
    with Session(eng) as db:
        panel = ls.season_panel(db, UID, WS)
    text = str(panel)
    assert "waiting for phase" not in text and "Not in the plan this week" not in text
    assert all(l["plan"]["status"] in ("in_plan", "priority", "none") for l in panel["ladders"])
