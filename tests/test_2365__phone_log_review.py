"""#2365: phone Log (17c), session detail (17j), review (17d). In-process (TestClient / node), test user only."""
from __future__ import annotations

import json
import subprocess
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import engine
from backend.models import ProcessedMutation, User, Workout, WorkoutSplit
from backend.services import mobile_bundle as mb
from backend.services.lap_rows import lap_rows

ROOT = Path(__file__).resolve().parents[1]
TODAY = date.today()


@pytest.fixture
def env(as_user):
    from backend.main import app

    uid = uuid.uuid4()
    with Session(engine) as s:
        s.add(User(id=uid, name=f"t2365-{uid.hex[:8]}"))
        s.commit()
    as_user(uid)
    yield uid, TestClient(app)
    with Session(engine) as s:
        wids = [w.id for w in s.query(Workout).filter(Workout.user_id == uid)]
        if wids:
            s.query(WorkoutSplit).filter(WorkoutSplit.workout_id.in_(wids)).delete(synchronize_session=False)
        for m in (ProcessedMutation, Workout):
            s.query(m).filter(m.user_id == uid).delete()
        s.query(User).filter(User.id == uid).delete()
        s.commit()


def _run(uid, days_ago, name="Run", reviewed=True, **kw):
    with Session(engine) as s:
        w = Workout(user_id=uid, workout_date=TODAY - timedelta(days=days_ago), name=name, workout_type="run", source="strava",
                    distance_km=8.0, duration_seconds=2400, avg_hr=150,
                    reviewed_at=datetime.now(timezone.utc) if reviewed else None, **kw)
        s.add(w)
        s.commit()
        return str(w.id)


def _bundle(uid):
    with Session(engine) as s:
        return json.loads(json.dumps(mb.build_bundle(s, uid, today=TODAY), default=str))


def _entries(b):
    return [e for w in b["log"]["weeks"] for e in w["entries"]]


def test_log_lists_last_21_days_with_nothing_to_review(env):  # AC: nothing to review -> Log still lists 21 days
    uid, _ = env
    ids = [_run(uid, d, name=f"R{d}") for d in (1, 5, 12, 19)]
    b = _bundle(uid)
    assert b["review"]["count"] == 0 and b["review_queue"] == []
    assert {e["id"] for e in _entries(b)} >= set(ids)
    assert all(w["summary"]["total_tss"] is not None and "total_distance_km" in w["summary"] for w in b["log"]["weeks"])


def test_rows_carry_rpe_race_name_and_type_state(env):  # AC: weeks with totals, review rows, rpe on the row
    uid, _ = env
    wid = _run(uid, 2, reviewed=False, session_effort=7)
    e = next(x for x in _entries(_bundle(uid)) if x["id"] == wid)
    assert e["session_effort"] == 7 and e["type_state"] == "suggested" and e["display_name"]


def test_hr_not_believable_is_none_in_laps_and_tiles():  # AC: server-marked HR shows a dash
    assert mb.clean_hr(0) is None and mb.clean_hr(-1) is None and mb.clean_hr(7) is None and mb.clean_hr(300) is None
    laps = lap_rows([SimpleNamespace(split_index=1, distance_km=1, duration_seconds=300, avg_hr=3),
                     SimpleNamespace(split_index=2, distance_km=1, duration_seconds=240, avg_hr=150)])
    assert [l["avg_hr"] for l in laps] == [None, 150]
    assert laps[1]["bar_pct"] == 100 and laps[0]["bar_pct"] == 80 and laps[0]["pace_seconds_per_km"] == 300


def test_session_detail_has_tiles_laps(env):  # AC: session detail from session_detail
    uid, _ = env
    wid = _run(uid, 3)
    with Session(engine) as s:
        s.add(WorkoutSplit(workout_id=uuid.UUID(wid), split_index=1, distance_km=1, duration_seconds=300, avg_hr=140))
        s.commit()
    d = _bundle(uid)["session_detail"][wid]
    assert d["tiles"]["avg_hr"] == 150 and d["laps"][0]["pace_seconds_per_km"] == 300 and "run_sections" in d


def test_review_offline_then_sync_matches_web(env):  # AC: reviewed run (type + RPE + note) syncs and the web Log shows the same
    uid, client = env
    wid = _run(uid, 1, reviewed=False)
    op = {"client_mutation_id": str(uuid.uuid4()), "op_type": "review_session",
          "created_at": datetime.now(timezone.utc).isoformat(),
          "payload": {"workout_id": wid, "run_subtype": "interval", "rpe": 7, "notes": "felt strong", "reviewed": True,
                      "updated_at": datetime.now(timezone.utc).isoformat()}}
    r = client.post("/api/mobile/sync", json={"ops": [op]})
    assert r.status_code == 200 and r.json()["ops"][0]["status"] == "applied", r.text
    b = _bundle(uid)
    assert b["review"]["count"] == 0 and wid not in [q["id"] for q in b["review_queue"]]
    web = client.get("/api/training-log", params={"from": (TODAY - timedelta(days=5)).isoformat(), "to": TODAY.isoformat()})
    assert web.status_code == 200
    row = next(e for wk in web.json()["weeks"] for e in wk["entries"] if e.get("id") == wid)
    assert row["run_subtype"] == "interval" and row["session_effort"] == 7 and row["notes"] == "felt strong"
    phone = next(e for e in _entries(b) if e["id"] == wid)
    assert phone["run_subtype"] == row["run_subtype"] and phone["session_effort"] == row["session_effort"]


def test_format_helpers_node():  # AC: formatting uses m/format.js
    code = ("const F=require(process.argv[1]);console.log(JSON.stringify([F.weekRange('2026-12-14','2026-12-20'),"
            "F.weekRange('2026-12-28','2027-01-03'),F.pace(461),F.clock(3943),F.clock(1745),F.shortDay('2026-12-16')]))")
    out = subprocess.run(["node", "-e", code, str(ROOT / "frontend/js/m/format.js")], capture_output=True, text=True, timeout=30)
    assert json.loads(out.stdout) == ["14–20 Dec", "28 Dec–3 Jan", "7:41", "1:05:43", "29:05", "Wed 16"]


def test_static_contract():  # AC: bundle only, outbox, filters, review steps, no old sheet
    js = (ROOT / "frontend/js/m/review.js").read_text()
    assert "MStore.getBundle()" in js and "fetch(" not in js and "MStore.putOutbox" in js and "MFormat" in js
    for key in ("All", "Runs", "Strength", "To review", "Save and next", "Open full session", "Open on web", "data-rpe", "review_session"):
        assert key in js, key
    assert "paintSheet" not in js
    css = (ROOT / "frontend/css/m-v3.css").read_text()
    assert "min-height: 54px" in css
    import re
    for size in re.findall(r"font-size: ([\d.]+)px", css[css.index("#2365"):]):
        assert float(size) >= 12, size
