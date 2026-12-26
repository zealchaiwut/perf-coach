"""#2396 (HH-1): one registry of sources, links table, Garmin tables.

DB tests need Postgres (DATABASE_URL); they skip on the SQLite fallback.
No network, no real Garmin key: all keys here are made up.
"""
from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from backend.services import source_registry as sr

ROOT = Path(__file__).resolve().parent.parent


def _old_merge(current, new):
    if not current or current == new:
        return new
    if current == "manual":
        return current
    return "strava,stryd"


# ── Registry ────────────────────────────────────────────────────────────────

def test_registry_entries_and_shape():
    assert set(sr.SOURCES) == {"garmin", "stryd", "strava", "file", "manual"}
    for s in sr.SOURCES.values():
        assert s.key and s.name and s.kind in sr.KINDS
        assert isinstance(s.gives, tuple)


def test_strava_stryd_only_behaviour_unchanged():
    for cur in (None, "", "manual", "strava", "stryd", "strava,stryd", "stryd,strava"):
        for new in ("strava", "stryd"):
            assert sr.merge_source(cur, new) == _old_merge(cur, new), (cur, new)


def test_legacy_values_still_valid_and_parsed():
    old = {"manual", "strava", "stryd", "strava,stryd", "stryd,strava", "both"}
    assert old <= sr.valid_source_values()
    assert sr.parse_source("both") == {"strava", "stryd"}
    assert sr.parse_source("stryd,strava") == {"strava", "stryd"}
    assert {"garmin", "file", "strava,garmin"} <= sr.valid_source_values()


def test_three_way_merge_reads_from_keys_not_text():
    # Three sources: text stays a valid pair; the links table carries the third.
    assert sr.merge_source("strava,stryd", "garmin") in sr.valid_source_values()
    assert sr.parse_source(sr.merge_source("strava", "garmin")) == {"strava", "garmin"}


def test_garmin_flag_keeps_active_keys_unchanged(monkeypatch):
    monkeypatch.delenv("GARMIN_SYNC_ENABLED", raising=False)
    assert sr.active_sync_keys() == ("strava", "stryd")
    monkeypatch.setenv("GARMIN_SYNC_ENABLED", "1")
    assert "garmin" in sr.active_sync_keys()


def test_model_constraint_matches_registry():
    from backend.models import Workout
    sql = next(c.sqltext.text for c in Workout.__table__.constraints
               if getattr(c, "name", None) == "ck_workouts_source_values")
    assert sql == sr.check_constraint_sql()
    assert "'garmin'" in sql and "'both'" in sql


# ── Search test: no new code that lists only strava and stryd ───────────────

_PAIR = re.compile(r"""(\(|\[|\{)\s*["']strava["']\s*,\s*["']stryd["']\s*(\)|\]|\})""")
_ALLOWED = {
    # Existing, intentionally per-provider code (own pull loops / UI labels).
    "backend/services/source_registry.py",
}


def test_no_hardcoded_strava_stryd_pairs_in_source_list_modules():
    modules = [
        "reconcile", "workout_merge", "sync_jobs", "sync_provider_status", "revamp_home",
        "review_queue", "plan_matching", "plan_match_apply", "week_view", "workout_reconcile",
        "dedupe", "training_log", "activity_streams", "home_cache", "strava_sync", "sync_runner",
    ]
    bad = []
    for m in modules:
        text = (ROOT / "backend/services" / f"{m}.py").read_text()
        for i, line in enumerate(text.splitlines(), 1):
            if _PAIR.search(line) and "Literal[" not in line:
                bad.append(f"{m}.py:{i}: {line.strip()}")
    assert not bad, bad
    for rel in ("backend/worker_app.py", "backend/main.py", "backend/routers/admin.py"):
        text = (ROOT / rel).read_text()
        assert not _PAIR.search(text), rel


# ── Garmin credentials: encrypted, no leaks, read-only ─────────────────────

def test_garmin_module_never_calls_out():
    text = (ROOT / "backend/services/garmin.py").read_text()
    for banned in ("requests", "httpx", "urllib", "garminconnect", "garth", "http://", "https://"):
        assert banned not in text, banned


def test_garmin_secrets_roundtrip_and_error_has_no_secret(monkeypatch):
    from cryptography.fernet import Fernet
    monkeypatch.setenv("STRYD_FERNET_KEY", Fernet.generate_key().decode())
    from backend.services import garmin
    from backend.models import GarminCredentials

    class FakeSession:
        def __init__(self): self.rows = []
        def query(self, _m): return self
        def filter(self, *_a): return self
        def first(self): return self.rows[0] if self.rows else None
        def add(self, r): self.rows.append(r)

    s = FakeSession()
    uid = uuid.uuid4()
    row = garmin.save_credentials(s, uid, api_key="made-up-key-123", token="made-up-token-456")
    assert "made-up-key-123" not in row.api_key_encrypted
    assert "made-up-token-456" not in row.token_encrypted
    assert garmin.get_secrets(s, uid) == {"api_key": "made-up-key-123", "token": "made-up-token-456"}
    garmin.record_error(s, uid, "x" * 1000)
    assert len(row.last_error) == 300 and row.state == "error"
    assert isinstance(row, GarminCredentials)


def test_garmin_sync_raises_until_connected():
    from backend.services import garmin
    with pytest.raises(garmin.GarminNotConfigured):
        garmin.sync_garmin("u")


# ── DB tests ────────────────────────────────────────────────────────────────

def _pg():
    from backend.db import engine
    if engine.dialect.name != "postgresql":
        pytest.skip("needs Postgres")
    return engine


@pytest.fixture
def db_user():
    from sqlalchemy.orm import Session
    from backend.models import User
    engine = _pg()
    with Session(engine) as s:
        u = User(name=f"t2396-{uuid.uuid4().hex[:8]}")
        s.add(u)
        s.commit()
        uid = u.id
    yield uid
    with Session(engine) as s:
        u = s.get(User, uid)
        if u is not None:
            s.delete(u)
            s.commit()


def _strava(uid, ext):
    from backend.models import StravaActivity
    return StravaActivity(user_id=uid, strava_activity_id=ext, start_time=datetime(2026, 1, 5, 1, tzinfo=timezone.utc),
                          activity_type="Run", name="Test run", distance_km=5, duration_seconds=1800, raw_payload={})


def test_links_follow_legacy_columns_and_garmin_values_accepted(db_user):
    from sqlalchemy.orm import Session
    from backend.models import Workout, WorkoutSourceLink
    with Session(_pg()) as s:
        a = _strava(db_user, uuid.uuid4().int % 10**12)
        s.add(a); s.flush()
        w = Workout(user_id=db_user, workout_date=date(2026, 1, 5), name="r", workout_type="run",
                    source="strava,garmin", strava_activity_pk=a.id)
        s.add(w); s.flush()
        assert sr.sync_links(s, [w]) == 1
        s.flush()
        assert sr.sources_from_links(s, [w.id]) == {w.id: {"strava"}}
        link = s.query(WorkoutSourceLink).one()
        assert link.joined_by == "rule" and link.source_row_id == a.id
        w.strava_activity_pk = None
        sr.sync_links(s, [w]); s.flush()
        assert sr.sources_from_links(s, [w.id]) == {}
        s.rollback()


def test_garmin_rows_delete_with_user():
    from sqlalchemy import text
    from sqlalchemy.orm import Session
    from backend.models import User, GarminActivity, GarminCredentials
    engine = _pg()
    with Session(engine) as s:
        u = User(name=f"t2396-{uuid.uuid4().hex[:8]}")
        s.add(u); s.flush()
        s.add(GarminActivity(user_id=u.id, garmin_activity_id="g-1", activity_type="running",
                             start_time=datetime(2026, 1, 5, tzinfo=timezone.utc), raw_payload={}))
        s.add(GarminCredentials(user_id=u.id))
        s.commit()
        uid = u.id
        s.delete(s.get(User, uid)); s.commit()
        for t in ("garmin_activities", "garmin_credentials"):
            assert s.execute(text(f"select count(*) from {t} where user_id=:u"), {"u": uid}).scalar() == 0


def test_removed_garmin_session_stays_removed(db_user):
    """A tombstone for a garmin activity is honoured by external_id helpers."""
    from sqlalchemy.orm import Session
    from backend.models import GarminActivity, RemovedActivity
    with Session(_pg()) as s:
        g = GarminActivity(user_id=db_user, garmin_activity_id="g-42", activity_type="running",
                           start_time=datetime(2026, 1, 5, tzinfo=timezone.utc), raw_payload={})
        s.add(g); s.flush()
        assert sr.external_id(s, "garmin", g.id) == "g-42"
        assert sr.external_id_of_act("garmin", g) == "g-42"
        s.add(RemovedActivity(user_id=db_user, source="garmin", external_id="g-42"))
        s.flush()
        removed = set(s.query(RemovedActivity.source, RemovedActivity.external_id)
                      .filter(RemovedActivity.user_id == db_user))
        assert ("garmin", sr.external_id_of_act("garmin", g)) in removed
        s.rollback()
