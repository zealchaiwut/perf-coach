"""Phone bundle stays fast: warm snapshot, cheap 304, and the same numbers as the web."""
import json
import time
import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session
from unittest.mock import patch

from backend.services import mobile_bundle as mb
from backend.services import revamp_home as rh
from tests import _sqlite_seed__2128 as seedmod

UID = uuid.uuid4()
TODAY = date(2026, 12, 16)
MON = date(2026, 12, 14)
COLD_QUERY_MAX = 220


@pytest.fixture(autouse=True)
def _light_home():
    """Keep the seeded SQLite run off the live database. Same stubs as the bundle parity suite."""
    with patch.object(rh, "week_planned_over_ceiling", return_value=None), \
            patch.object(rh, "_v4_kpi_trends", return_value={"ctl": [], "atl": [], "tsb": []}), \
            patch("backend.services.training_load._tss_rows", return_value={}), \
            patch.object(rh, "build_form", return_value={"ctl": 0, "atl": 0, "tsb": 0, "line": ""}):
        yield


@pytest.fixture()
def client():
    import backend.auth as auth_mod
    import backend.db as db_mod
    import backend.main as main_mod
    import backend.routers.mobile as mobile_mod
    from backend.auth import COOKIE_NAME, CSRF_COOKIE_NAME, create_session_cookie, generate_csrf_token
    from backend.main import app

    eng = seedmod.make_engine()
    eng.raw_connection().driver_connection.create_function("now", 0, lambda: "2026-12-16 08:00:00")
    seedmod.seed(eng, UID, MON, n_exercises=8)
    saved = (db_mod.engine, main_mod.engine, mobile_mod.engine, auth_mod.engine)
    db_mod.engine = eng
    main_mod.engine = eng
    mobile_mod.engine = eng
    auth_mod.engine = eng
    app.dependency_overrides[auth_mod.resolve_user] = lambda: type("U", (), {
        "id": UID, "name": "t2128", "is_admin": False, "is_active": True,
    })()
    c = TestClient(app)
    token = generate_csrf_token()
    c.cookies.set(COOKIE_NAME, create_session_cookie(str(UID), time.time()))
    c.cookies.set(CSRF_COOKIE_NAME, token)
    c.headers["X-CSRF-Token"] = token
    yield c, eng
    app.dependency_overrides.pop(auth_mod.resolve_user, None)
    db_mod.engine, main_mod.engine, mobile_mod.engine, auth_mod.engine = saved


def test_warm_call_is_cached_and_304_skips_the_build(client, monkeypatch):
    c, _eng = client
    calls = {"n": 0}
    real = mb.build_bundle

    def wrapped(*a, **k):
        calls["n"] += 1
        return real(*a, **k)

    monkeypatch.setattr(mb, "build_bundle", wrapped)
    t0 = time.perf_counter()
    first = c.get("/api/mobile/bundle?days=7")
    assert first.status_code == 200, first.text
    assert calls["n"] == 1
    assert "home;dur=" in first.headers.get("server-timing", "") or "bundle" in first.headers.get("server-timing", "")

    t1 = time.perf_counter()
    warm = c.get("/api/mobile/bundle?days=7")
    warm_s = time.perf_counter() - t1
    assert warm.status_code == 200
    assert calls["n"] == 1  # snapshot, not another build
    assert warm_s <= 0.3, warm_s
    assert "bundle_cache" in warm.headers.get("server-timing", "")
    assert warm.headers["etag"] == first.headers["etag"]

    monkeypatch.setattr(mb, "build_bundle", lambda *a, **k: (_ for _ in ()).throw(AssertionError("built")))
    t2 = time.perf_counter()
    cached = c.get("/api/mobile/bundle?days=7", headers={"If-None-Match": first.headers["etag"]})
    assert time.perf_counter() - t2 <= 0.1
    assert cached.status_code == 304
    assert cached.headers["etag"] == first.headers["etag"]
    assert time.perf_counter() - t0 > 0  # the cold call did the work


def test_weigh_in_changes_etag_and_weight(client):
    c, _eng = client
    first = c.get("/api/mobile/bundle?days=7")
    assert first.status_code == 200, first.text
    posted = c.post("/api/weight-entries", json={"entry_date": "2026-12-16", "weight_kg": 90.4})
    assert posted.status_code == 201, posted.text
    nxt = c.get("/api/mobile/bundle?days=7")
    assert nxt.status_code == 200
    assert nxt.headers["etag"] != first.headers["etag"]
    body = nxt.json()["body"]
    assert body["last_weigh_in"]["kg"] == 90.4


def test_cold_build_query_count_stays_bounded(client):
    c, eng = client
    stmts = []

    def _before(conn, cur, statement, *a):
        stmts.append(statement)

    event.listen(eng, "before_cursor_execute", _before)
    try:
        r = c.get("/api/mobile/bundle?days=7")
    finally:
        event.remove(eng, "before_cursor_execute", _before)
    assert r.status_code == 200, r.text
    assert len(stmts) <= COLD_QUERY_MAX, len(stmts)


def test_bundle_numbers_match_home_and_week(client):
    from backend.services.review_queue import review_queue
    from backend.services.week_view import week_payload

    _c, eng = client
    with Session(eng) as s:
        bundle = mb.build_bundle(s, UID, today=TODAY)
        web_home = rh.build_home_v4(s, UID, TODAY)
        web_week = week_payload(UID, MON, session=s, today=TODAY)
        web_queue = json.loads(json.dumps(review_queue(s, UID, TODAY), default=str))
    assert bundle["home"]["kpis"] == json.loads(json.dumps(web_home["kpis"], default=str))
    assert bundle["week"]["this_week"] == json.loads(json.dumps(web_week, default=str))
    assert bundle["review_queue"] == web_queue


def test_two_reads_share_an_etag_until_the_version_changes():
    eng = seedmod.make_engine()
    eng.raw_connection().driver_connection.create_function("now", 0, lambda: "2026-12-16 08:00:00")
    seedmod.seed(eng, UID, MON, n_exercises=3)
    from backend.services import home_cache
    from backend.services.data_version import bump_data_version

    with Session(eng) as s:
        a = mb.bundle_etag_cheap(s, UID, TODAY, 7)
        b = mb.bundle_etag_cheap(s, UID, TODAY, 7)
        assert a == b
        bump_data_version(s, UID)
        s.commit()
        assert mb.bundle_etag_cheap(s, UID, TODAY, 7) != a
    home_cache.invalidate(UID)
    with Session(eng) as s:
        assert mb.bundle_etag_cheap(s, UID, TODAY, 7) != a
