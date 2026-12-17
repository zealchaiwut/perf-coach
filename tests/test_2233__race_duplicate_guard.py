"""#2233: server-side duplicate/freeze guard on race create + rename clash on PATCH.

Runs POST/PATCH /api/races through TestClient against an in-memory SQLite
holding only the races table; the clock is a fake via race_guard.now.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.pool import StaticPool

import backend.main as m
from backend.auth import resolve_user
from backend.models import Race
from backend.services import race_guard

UID = uuid.UUID("aaaaaaaa-0000-0000-0000-00000000a233")


class _User:
    id = UID
    name = "u2233"
    is_admin = False
    is_active = True


class Clock:
    t = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.t


@pytest.fixture
def env(monkeypatch):
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(eng, "connect")
    def _fn(dbapi, _rec):
        dbapi.create_function("now", 0, lambda: "2026-12-17 12:00:00")
        dbapi.create_function("gen_random_uuid", 0, lambda: uuid.uuid4().hex)

    Race.__table__.create(eng)

    @event.listens_for(Race, "before_insert")
    def _ids(mapper, conn, target):
        if target.id is None:
            target.id = uuid.uuid4()
        if target.created_at is None:
            target.created_at = race_guard.now()

    clock = Clock()
    monkeypatch.setattr(m, "engine", eng)
    monkeypatch.setattr(race_guard, "now", clock)
    monkeypatch.setattr(m, "_race_dict_enriched", lambda s, u, r, autolink=False: {"id": str(r.id), "name": r.name})
    import backend.services.race_calibration as rc
    monkeypatch.setattr(rc, "after_race_write", lambda *a, **k: None)
    m.app.dependency_overrides[resolve_user] = lambda: _User()
    yield TestClient(m.app), clock
    m.app.dependency_overrides.pop(resolve_user, None)
    event.remove(Race, "before_insert", _ids)


def _post(c, name="RAM Hero Run 21K 2027", date="2027-01-10"):
    return c.post("/api/races", json={"name": name, "date": date, "distance_km": 21.1, "priority": "A"})


def test_duplicate_name_and_date_is_409_case_whitespace_insensitive(env):
    c, clock = env
    assert _post(c).status_code == 201
    clock.t += timedelta(seconds=120)
    r = _post(c, name="  ram hero  RUN 21k 2027 ")
    assert r.status_code == 409


def test_second_create_within_freeze_is_409_then_201_after(env):
    c, clock = env
    assert _post(c).status_code == 201
    clock.t += timedelta(seconds=race_guard.RACE_CREATE_FREEZE_SECONDS - 1)
    r = _post(c, name="Other", date="2027-02-01")
    assert r.status_code == 409
    assert race_guard.FREEZE_MESSAGE in r.text
    clock.t += timedelta(seconds=2)
    assert _post(c, name="Other", date="2027-02-01").status_code == 201


def test_same_name_different_date_allowed_after_freeze(env):
    c, clock = env
    assert _post(c).status_code == 201
    clock.t += timedelta(seconds=60)
    assert _post(c, date="2027-06-01").status_code == 201


def test_patch_not_frozen_and_rename_clash_is_409(env):
    c, clock = env
    a = _post(c, name="A", date="2027-03-01").json()["id"]
    clock.t += timedelta(seconds=60)
    b = _post(c, name="B", date="2027-03-01").json()["id"]
    # immediately edit: no freeze
    assert c.patch(f"/api/races/{b}", json={"notes": "x"}).status_code == 200
    assert c.patch(f"/api/races/{b}", json={"name": "B2"}).status_code == 200
    # rename clash on same date
    assert c.patch(f"/api/races/{b}", json={"name": " a "}).status_code == 409
    # saving own name unchanged is fine
    assert c.patch(f"/api/races/{a}", json={"name": "A"}).status_code == 200
