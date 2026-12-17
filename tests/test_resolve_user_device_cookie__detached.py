"""Regression: device-cookie auth must return a usable User.

resolve_user's device branch commits (touch_device) inside its Session, which
expires the User; once the Session closed, the first ``user.id`` raised
DetachedInstanceError and every authed API call 500'd.
"""
from __future__ import annotations

import asyncio
import uuid

import pytest
from datetime import datetime, timezone

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from starlette.datastructures import State

from backend import auth
from backend.models import DeviceSession, User
from backend.services.device_sessions import DEVICE_COOKIE_NAME, issue_device_session


class _Req:
    def __init__(self, cookies):
        self.headers = {}
        self.cookies = cookies
        self.state = State()


@pytest.fixture()
def engine(monkeypatch):
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    # models use server_default=now(); SQLite has no such function.
    @event.listens_for(eng, "connect")
    def _now(dbapi_conn, _rec):
        dbapi_conn.create_function(
            "now", 0, lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        )

    @event.listens_for(eng, "connect")
    def _uuid(dbapi_conn, _rec):
        dbapi_conn.create_function("gen_random_uuid", 0, lambda: uuid.uuid4().hex)

    User.__table__.create(eng)
    DeviceSession.__table__.create(eng)
    monkeypatch.setattr(auth, "engine", eng)
    return eng


def test_device_cookie_user_readable_after_session_closes(engine):
    with Session(engine) as db:
        user = User(name="dev-user", password_hash="x")
        db.add(user)
        db.flush()
        _, raw, _ = issue_device_session(db, user.id)
        uid = user.id
        db.commit()

    req = _Req({DEVICE_COOKIE_NAME: raw})
    resolved = asyncio.run(auth.resolve_user(req, None))

    assert resolved.id == uid  # raised DetachedInstanceError before the fix
    assert resolved.name == "dev-user"
    row = req.state.device_session_row
    assert row.user_id == uid
    assert row.id is not None
