"""#2176 scope item 4: GET /api/auth/me and GET /api/sync/status run no more
queries than they need today. Counted with a SQLAlchemy event listener on
seeded SQLite data (in-process TestClient, no live HTTP).

Ceilings are the measured counts; raise them only with a reason.
"""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.pool import StaticPool

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):  # lets Postgres-only tables DDL on SQLite
    return "JSON"


ME_QUERIES = 2          # users row (auth) + weight-target lookup
SYNC_STATUS_QUERIES = 16  # users row (auth) + per-provider status snapshots + worker_job_runs


@pytest.fixture
def seeded(monkeypatch):
    import backend.auth as auth_mod
    import backend.main as main_mod
    from backend.models import User

    eng = create_engine("sqlite://", poolclass=StaticPool,
                        connect_args={"check_same_thread": False})
    from sqlalchemy.orm import Session

    @event.listens_for(eng, "connect")
    def _fns(dbapi, _rec):
        import datetime as _dt
        dbapi.create_function("now", 0, lambda: _dt.datetime.utcnow().isoformat(" "))
        dbapi.create_function("gen_random_uuid", 0, lambda: uuid.uuid4().hex)

    from backend.models import Base
    for table in Base.metadata.sorted_tables:
        try:  # Postgres-only defaults (::jsonb) can't render on SQLite; skip those
            table.create(eng, checkfirst=True)
        except Exception:
            pass
    uid = uuid.uuid4()
    with Session(eng) as s:
        s.add(User(id=uid, name="qc-user", is_admin=False, is_active=True,
                   password_hash="x"))
        s.commit()
    monkeypatch.setattr(auth_mod, "engine", eng)
    monkeypatch.setattr(main_mod, "engine", eng)
    client = TestClient(main_mod.app)
    client.cookies.set(auth_mod.COOKIE_NAME,
                       auth_mod.create_session_cookie(str(uid), __import__("time").time()))
    return client, eng


def _count(eng, fn):
    stmts = []

    def _before(conn, cur, statement, *a):
        stmts.append(statement)

    event.listen(eng, "before_cursor_execute", _before)
    try:
        resp = fn()
    finally:
        event.remove(eng, "before_cursor_execute", _before)
    return resp, stmts


def test_auth_me_query_count(seeded):
    client, eng = seeded
    resp, stmts = _count(eng, lambda: client.get("/api/auth/me"))
    assert resp.status_code == 200, resp.text
    assert 1 <= len(stmts) <= ME_QUERIES, stmts


def test_sync_status_query_count(seeded):
    client, eng = seeded
    resp, stmts = _count(eng, lambda: client.get("/api/sync/status"))
    assert resp.status_code == 200, resp.text
    assert len(stmts) <= SYNC_STATUS_QUERIES, stmts
