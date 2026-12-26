"""#2396 AC "Strava+Stryd only: every page and total is the same as before".

Seeds a test user with Strava-only, Stryd-only and merged Strava+Stryd runs, then
compares the Log, Week, Season (month) and Home payloads with a golden file that
was recorded on the code from before the source registry (origin/sprint/sprint-200).
Ids, timestamps and uuids are normalised. Set SNAPSHOT_RECORD=1 to re-record.
Needs Postgres; skipped on the SQLite fallback. In-process TestClient, no network.
"""
from __future__ import annotations

import json
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

GOLDEN = Path(__file__).parent / "snapshots" / "source_payloads_2396.json"
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_NAME = re.compile(r"snap2396-[0-9a-f]{8}", re.I)
_VOLATILE = {"generated_at", "computed_at", "updated_at", "created_at", "now", "as_of", "server_time",
             "last_sync_at", "last_synced_at", "synced_at", "cached_at", "ts", "age_seconds", "id", "ids"}
# Days are fixed so the payload does not depend on today's date for the seeded runs.
_MON = date(2026, 3, 2)


def _norm(o):
    if isinstance(o, dict):
        return {k: _norm(v) for k, v in sorted(o.items()) if k not in _VOLATILE}
    if isinstance(o, list):
        return [_norm(v) for v in o]
    if isinstance(o, str):
        return _NAME.sub("<user>", _UUID.sub("<uuid>", o))
    if isinstance(o, float):
        return round(o, 4)
    return o


@pytest.fixture
def seeded(as_user):
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.models import StravaActivity, StrydActivity, User, Workout
    if engine.dialect.name != "postgresql":
        pytest.skip("needs Postgres")
    with Session(engine) as s:
        u = User(name=f"snap2396-{uuid.uuid4().hex[:8]}")
        s.add(u); s.flush()
        uid = u.id
        spec = [  # (day offset, source, km)
            (0, "strava", 8.0), (1, "stryd", 6.0), (2, "strava,stryd", 10.0), (4, "manual", 5.0),
            (7, "strava", 12.0), (9, "strava,stryd", 7.5),
        ]
        for n, (off, src, km) in enumerate(spec):
            d = _MON + timedelta(days=off)
            st = datetime(d.year, d.month, d.day, 0, 30, tzinfo=timezone.utc)
            w = Workout(user_id=uid, workout_date=d, name=f"Run {n}", workout_type="run", source=src,
                        distance_km=km, duration_seconds=int(km * 330), avg_hr=150, start_time=st)
            if "strava" in src:
                a = StravaActivity(user_id=uid, strava_activity_id=9_000_000 + n, start_time=st,
                                   activity_type="Run", name=f"Run {n}", distance_km=km,
                                   duration_seconds=int(km * 330), raw_payload={})
                s.add(a); s.flush(); w.strava_activity_pk = a.id
            if "stryd" in src:
                b = StrydActivity(user_id=uid, stryd_activity_id=8_000_000 + n, start_time=st,
                                  name=f"Run {n}", distance_km=km, duration_seconds=int(km * 330), raw_payload={})
                s.add(b); s.flush(); w.stryd_activity_pk = b.id
            s.add(w)
        s.commit()
    as_user(uid)
    yield uid
    with Session(engine) as s:
        u = s.get(User, uid)
        if u is not None:
            s.delete(u); s.commit()


def test_log_week_season_home_payloads_unchanged(seeded):
    from fastapi.testclient import TestClient
    from backend.main import app
    c = TestClient(app)
    end = _MON + timedelta(days=13)
    urls = {
        "log": f"/api/training-log?from={_MON}&to={end}",
        "week": f"/api/plan/revamp-week?week_start={_MON}",
        "season": "/api/training/month?month=2026-03",
        "workouts": f"/api/workouts?from={_MON}&to={end}",
        "home": "/api/home/revamp",
    }
    got = {}
    for k, u in urls.items():
        r = c.get(u)
        got[k] = {"status": r.status_code, "body": _norm(r.json()) if r.headers.get("content-type", "").startswith("application/json") else None}
    # Always real content for the log: the seeded runs must show up.
    assert got["log"]["status"] == 200 and "Run 2" in json.dumps(got["log"]["body"])
    if os.environ.get("SNAPSHOT_RECORD") == "1":
        GOLDEN.write_text(json.dumps(got, indent=1, sort_keys=True, default=str))
        pytest.skip("recorded")
    want = json.loads(GOLDEN.read_text())
    got = json.loads(json.dumps(got, sort_keys=True, default=str))
    for k in want:
        assert got[k] == want[k], f"{k} payload changed"
