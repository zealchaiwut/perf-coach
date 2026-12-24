"""Shared fixtures for #2354 tests: a throwaway user with a duplicated run, in-process TestClient."""
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.auth import resolve_user
from backend.db import engine
from backend.main import app
from backend.models import User, Workout


@pytest.fixture
def test_user():
    # These tests write rows: refuse to run unless the engine is a local Postgres (never Neon).
    if engine.url.host not in ("localhost", "127.0.0.1"):
        pytest.skip(f"refusing to write to non-local DB {engine.url.host}; use a local Postgres")
    with Session(engine) as s:
        u = User(name=f"t2354_{uuid.uuid4().hex[:8]}")
        s.add(u)
        s.commit()
        uid = u.id
    app.dependency_overrides[resolve_user] = lambda: _U(uid)
    yield uid
    app.dependency_overrides.pop(resolve_user, None)
    with Session(engine) as s:
        s.execute(text("DELETE FROM training_load_snapshots WHERE user_id=:u"), {"u": uid})
        s.execute(text("DELETE FROM users WHERE id=:u"), {"u": uid})
        s.commit()


class _U:
    def __init__(self, uid):
        self.id = uid
        self.name = "t"
        self.is_admin = False


@pytest.fixture
def client(test_user):
    return TestClient(app)


def add_run(uid, day, *, source, km, secs, tss, start=None, **kw):
    with Session(engine) as s:
        w = Workout(user_id=uid, workout_date=day, name=f"run-{source}", workout_type="run",
                    source=source, distance_km=km, duration_seconds=secs, tss=tss, tss_source="hr",
                    start_time=start, **kw)
        s.add(w)
        s.commit()
        return w.id


def totals(uid):
    with engine.connect() as c:
        return c.execute(text("SELECT COALESCE(SUM(tss),0), count(*) FROM workouts WHERE user_id=:u AND hidden_at IS NULL"),
                         {"u": uid}).first()
