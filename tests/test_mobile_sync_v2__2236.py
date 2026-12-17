"""O-2 (#2236): POST /api/mobile/sync replays v2 kinds through the web's services."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import engine
from backend.models import (
    DailyMetric, PlannedSession, ProcessedMutation, SessionTemplateOverride, User, WeightEntry, Workout,
)

DAY = date(2026, 12, 16)


def _op(kind, payload, base_version=None, mid=None):
    return {
        "client_mutation_id": mid or str(uuid.uuid4()),
        "kind": kind,
        "payload": payload,
        "base_version": base_version,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


@pytest.fixture
def env(as_user):
    from backend.main import app

    uid = uuid.uuid4()
    with Session(engine) as s:
        s.add(User(id=uid, name=f"sync2-{uid.hex[:8]}"))
        s.commit()
    as_user(uid)
    yield uid, TestClient(app)
    with Session(engine) as s:
        for m in (ProcessedMutation, WeightEntry, DailyMetric, SessionTemplateOverride, PlannedSession, Workout):
            s.query(m).filter(m.user_id == uid).delete()
        s.query(User).filter(User.id == uid).delete()
        s.commit()


def _workout(uid, **kw):
    with Session(engine) as s:
        w = Workout(user_id=uid, workout_date=DAY, name="Intervals", workout_type="run", source="strava", **kw)
        s.add(w)
        s.commit()
        return str(w.id)


def _get(wid):
    with Session(engine) as s:
        return s.get(Workout, uuid.UUID(wid))


def _sync(client, *ops):
    r = client.post("/api/mobile/sync", json={"ops": list(ops)})
    assert r.status_code == 200, r.text
    return r.json()["ops"]


def test_review_set_type_matches_web_patch(env):
    uid, c = env
    a, b = _workout(uid), _workout(uid)
    assert c.patch(f"/api/workouts/{a}", json={"run_subtype": "intervals"}).status_code == 200
    res = _sync(c, _op("review.set_type", {"workout_id": b, "type": "intervals"}))[0]
    assert res["status"] == "ok" and res["record"]["run_subtype"] == "interval"
    assert _get(a).run_subtype == _get(b).run_subtype == "interval"


def test_review_set_type_invalid_is_rejected_with_field(env):
    uid, c = env
    res = _sync(c, _op("review.set_type", {"workout_id": _workout(uid), "type": "zigzag"}))[0]
    assert res["status"] == "rejected" and res["field"] == "type" and res["error"]


def test_review_rpe_and_note_match_web(env):
    uid, c = env
    a, b = _workout(uid), _workout(uid)
    assert c.patch(f"/api/workouts/{a}", json={"session_effort": 7, "remarks": "felt ok"}).status_code == 200
    res = _sync(
        c,
        _op("review.set_rpe", {"workout_id": b, "rpe": 7}),
        _op("review.note", {"workout_id": b, "notes": "felt ok"}),
    )
    assert [r["status"] for r in res] == ["ok", "ok"]
    wa, wb = _get(a), _get(b)
    assert (wa.session_effort, wa.remarks) == (wb.session_effort, wb.remarks) == (7, "felt ok")


def test_review_rpe_out_of_range_rejected(env):
    uid, c = env
    res = _sync(c, _op("review.set_rpe", {"workout_id": _workout(uid), "rpe": 11}))[0]
    assert res["status"] == "rejected" and res["field"] == "rpe"


def test_confirm_suggested_matches_web_review(env):
    uid, c = env
    a, b = _workout(uid), _workout(uid)
    assert c.post(f"/api/workouts/{a}/review").status_code == 200
    res = _sync(c, _op("review.confirm_suggested", {"workout_id": b}))[0]
    assert res["status"] == "ok"
    assert _get(a).reviewed_at is not None and _get(b).reviewed_at is not None


def test_other_users_workout_not_found(env):
    uid, c = env
    other = uuid.uuid4()
    with Session(engine) as s:
        s.add(User(id=other, name=f"o-{other.hex[:6]}"))
        s.commit()
    try:
        wid = _workout(other)
        res = _sync(c, _op("review.note", {"workout_id": wid, "notes": "x"}))[0]
        assert res["status"] == "rejected"
        assert _get(wid).remarks is None
    finally:
        with Session(engine) as s:
            s.query(Workout).filter(Workout.user_id == other).delete()
            s.query(User).filter(User.id == other).delete()
            s.commit()


def test_checkin_set_matches_web_body_log(env):
    uid, c = env
    res = _sync(c, _op("checkin.set", {"date": "2026-12-15", "weight_kg": 66.4, "feet": 2, "steps": 8123}))[0]
    assert res["status"] == "ok"
    with Session(engine) as s:
        w = s.query(WeightEntry).filter_by(user_id=uid, entry_date=date(2026, 12, 15)).one()
        d = s.query(DailyMetric).filter_by(user_id=uid, metric_date=date(2026, 12, 15)).one()
        assert (float(w.weight_kg), d.feet, d.steps, d.steps_source) == (66.4, 2, 8123, "manual")
    bad = _sync(c, _op("checkin.set", {"date": "2026-12-15", "feet": 9}))[0]
    assert bad["status"] == "rejected" and bad["field"] == "feet"


def test_swap_recorded_writes_override_like_gym_edit_log(env):
    uid, c = env
    res = _sync(c, _op("gym.swap_recorded", {"template_key": "light", "from": "Squat", "to": "Leg press"}))[0]
    assert res["status"] == "ok"
    with Session(engine) as s:
        row = s.query(SessionTemplateOverride).filter_by(user_id=uid, exercise_key="squat").one()
        assert row.override["replacement"] == "Leg press"


def _draft(uid, **kw):
    with Session(engine) as s:
        p = PlannedSession(
            user_id=uid, planned_date=DAY + timedelta(days=3), session_type="run",
            name="Easy", plan_source="draft", status="draft", **kw,
        )
        s.add(p)
        s.commit()
        return str(p.id)


def test_keep_and_discard_draft_match_web(env):
    uid, c = env
    a, b, d1, d2 = _draft(uid), _draft(uid), _draft(uid), _draft(uid)
    assert c.post(f"/api/plan/drafts/{a}/accept").status_code == 200
    res = _sync(c, _op("planned.keep_draft", {"session_id": b}), _op("planned.discard_draft", {"session_id": d1}))
    assert [r["status"] for r in res] == ["ok", "ok"]
    with Session(engine) as s:
        pa, pb = s.get(PlannedSession, uuid.UUID(a)), s.get(PlannedSession, uuid.UUID(b))
        assert (pa.plan_source, pa.status) == (pb.plan_source, pb.status)
        assert s.get(PlannedSession, uuid.UUID(d1)) is None
        assert s.get(PlannedSession, uuid.UUID(d2)) is not None
    again = _sync(c, _op("planned.keep_draft", {"session_id": b}))[0]
    assert again["status"] == "rejected"


def test_strength_log_session_sets_tss_from_server_and_links_plan(env):
    uid, c = env
    with Session(engine) as s:
        p = PlannedSession(user_id=uid, planned_date=DAY, session_type="strength", name="Light", plan_source="mine", status="planned")
        s.add(p)
        s.commit()
        pid = str(p.id)
    ex = [{"name": "Squat", "section": "main", "sets": [{"reps": 5, "kg": 60, "done": True}]}]
    res = _sync(c, _op("strength.log_session", {"session_id": pid, "date": DAY.isoformat(), "exercises": ex, "duration_seconds": 2400, "session_rpe": 7}))[0]
    assert res["status"] == "ok", res
    assert "tss" in res["record"]  # TSS comes from the server, never the phone
    with Session(engine) as s:
        p = s.get(PlannedSession, uuid.UUID(pid))
        assert str(p.matched_workout_id) == res["record"]["workout_id"]
        w = s.get(Workout, p.matched_workout_id)
        assert w.workout_type == "strength" and w.session_effort == 7
    again = _sync(c, _op("strength.log_session", {"session_id": pid, "date": DAY.isoformat(), "exercises": ex}, mid=res["client_mutation_id"]))[0]
    assert again["record"] == res["record"]


def test_replay_same_batch_changes_nothing(env):
    uid, c = env
    wid = _workout(uid)
    ops = [
        _op("review.set_rpe", {"workout_id": wid, "rpe": 6}),
        _op("checkin.set", {"date": "2026-12-15", "weight_kg": 70.0}),
    ]
    first = _sync(c, *ops)
    snap = _get(wid).session_effort
    with Session(engine) as s:
        ver = s.get(User, uid).data_version
    second = _sync(c, *ops)
    assert [r["status"] for r in first] == ["ok", "ok"]
    assert [r["status"] for r in second] == ["ok", "ok"]
    assert [r.get("record") for r in first] == [r.get("record") for r in second]
    assert _get(wid).session_effort == snap
    with Session(engine) as s:
        assert s.get(User, uid).data_version == ver


def test_applied_mutation_invalidates_home_cache_and_bumps_bundle_etag(env, monkeypatch):
    uid, c = env
    from backend.services import home_cache

    calls = []
    monkeypatch.setattr(home_cache, "invalidate", lambda u=None: calls.append(u))
    before = c.get("/api/mobile/bundle").headers["etag"]
    _sync(c, _op("checkin.set", {"date": "2026-12-15", "weight_kg": 69.0}))
    after = c.get("/api/mobile/bundle").headers["etag"]
    assert calls == [uid] and before != after


def test_unknown_kind_never_dropped_silently(env):
    _, c = env
    res = _sync(c, _op("nope.nothing", {}))
    assert len(res) == 1 and res[0]["status"] in ("invalid", "rejected")


def test_phone_has_no_tss_calculator():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    assert not (root / "frontend/js/m/tss.js").exists()
