"""#2170: parallel Home build equals serial; fast + slow equals the one-part payload (SQLite, in-process)."""
from __future__ import annotations

import json
import uuid
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.services import revamp_home as rh

DAY = date(2026, 12, 13)
GOLDEN = Path(__file__).parent / "fixtures" / "home_revamp_golden.json"


def _fake_sections(monkeypatch):
    """Stub every section owner with deterministic data (no DB), a race item today in the board."""
    board = {"view": {"totals": {"tss": 120}, "race_items": [{"id": "race-abc", "kind": "race"}]},
             "days": [{"date": DAY.isoformat(), "items": [{"id": "race-abc", "kind": "race", "status": "planned"}]}]}
    monkeypatch.setattr(rh, "week_board", lambda *a, **k: json.loads(json.dumps(board)))
    monkeypatch.setattr(rh, "build_providers", lambda *a, **k: {})
    monkeypatch.setattr(rh, "build_chips", lambda *a, **k: [])
    monkeypatch.setattr(rh, "build_alerts", lambda **k: [])
    monkeypatch.setattr(rh, "build_form", lambda *a, **k: {"ctl": 40.0, "atl": 45.0, "tsb": -5.0, "line": "x"})
    monkeypatch.setattr(rh, "_v4_kpi_trends", lambda *a, **k: {"ctl": [], "atl": [], "tsb": []})
    monkeypatch.setattr(rh, "_v4_kpi_race", lambda *a, **k: {"name": "Adda"})
    monkeypatch.setattr(rh, "_v4_header", lambda *a, **k: {"line": "Sun 13 Dec"})
    monkeypatch.setattr(rh, "_v4_next_race", lambda s, u, t, nb: {"available": True, "name": "Adda"})
    monkeypatch.setattr(rh, "_v4_your_days", lambda *a, **k: {"groups": [{"id": "race-abc"}]})
    monkeypatch.setattr(rh, "_v4_run_mix", lambda *a, **k: {"easy": 2})
    monkeypatch.setattr(rh, "_v4_acwr_trend", lambda *a, **k: [1.0])
    monkeypatch.setattr(rh, "newest_due", lambda *a, **k: None)
    monkeypatch.setattr(rh, "checkin_state", lambda *a, **k: None)
    monkeypatch.setattr(rh, "week_planned_over_ceiling", lambda *a, **k: False)
    import backend.services.review_queue as rq, backend.services.weekly_checkin as wc
    import backend.services.body_log_store as bl, backend.services.body_log_weight_card as bw
    import backend.services.home_kpi_lines as hk, backend.services.revamp_trends as rt
    import backend.services.long_run_ladder as lr, backend.services.race_list as rl
    import backend.services.training_load as tl, backend.services.acwr as acwr
    import backend.services.radar_cache as rc, backend.services.axis_strength as ax
    import backend.services.axis_snapshot as asn
    monkeypatch.setattr(rq, "review_queue", lambda *a, **k: [{"id": "w1"}])
    monkeypatch.setattr(wc, "get_or_create_checkin", lambda *a, **k: (None, {}))
    monkeypatch.setattr(wc, "checkin_payload", lambda *a, **k: {"w": 1})
    monkeypatch.setattr(bl, "body_log_day_payload", lambda *a, **k: {"d": 1})
    monkeypatch.setattr(bl, "_weight_rows", lambda *a, **k: [])
    monkeypatch.setattr(bw, "weight_card_payload", lambda *a, **k: {"w": 70})
    monkeypatch.setattr(hk, "kpi_lines", lambda k: {"a": 1})
    monkeypatch.setattr(hk, "week_strip_payload", lambda b, t, wt=None: {"sessions": [], "days": [1]})
    monkeypatch.setattr(hk, "checkin_card_payload", lambda *a, **k: {"c": 1})
    monkeypatch.setattr(hk, "signal_card", lambda *a, **k: {"s": 1})
    monkeypatch.setattr(hk, "load_card", lambda l, t, m, n: {"load": [l, t, m, n]})
    monkeypatch.setattr(hk, "trend_card", lambda *a, **k: {"t": 1})
    monkeypatch.setattr(hk, "anchors_card", lambda *a, **k: {"a": 1})
    monkeypatch.setattr(hk, "results_card", lambda r, n: {"r": r, "n": n})
    monkeypatch.setattr(rt, "trends_payload", lambda *a, **k: {"weekly_load": [1]})
    monkeypatch.setattr(lr, "long_run_ladder_payload", lambda *a, **k: [2])
    monkeypatch.setattr(rl, "build_race_list", lambda *a, **k: {"completed": [{"id": "race-old"}]})
    monkeypatch.setattr(tl, "daily_tss_series", lambda *a, **k: [(DAY, 10.0)])
    monkeypatch.setattr(acwr, "compute_acwr", lambda v: {"ratio": 1.1})
    monkeypatch.setattr(rc, "get_radar_payload", lambda *a, **k: {"axes": []})
    monkeypatch.setattr(rh, "build_focus_teaser", lambda *a, **k: {"label": "x"})
    monkeypatch.setattr(ax, "get_anchors_view", lambda *a, **k: {"first": None})
    monkeypatch.setattr(asn, "snapshot_row_on_or_before", lambda *a, **k: None)
    import backend.services.session_axis_signal as sas
    monkeypatch.setattr(sas, "axis_signal_summary", lambda rows: [])


@pytest.fixture()
def sess(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    _fake_sections(monkeypatch)
    from sqlalchemy.pool import StaticPool

    from backend.models import Decision, Workout

    eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    from sqlalchemy.dialects.postgresql import JSONB
    from sqlalchemy.ext.compiler import compiles

    compiles(JSONB, "sqlite")(lambda el, comp, **kw: "JSON")  # SQLite stand-in for the JSONB columns
    Decision.__table__.create(eng)
    Workout.__table__.create(eng)
    with Session(eng) as s:
        yield s


def test_parallel_equals_serial(sess):
    uid = uuid.uuid4()
    serial = rh.build_home_v4(sess, uid, DAY, parallel=False)
    par = rh.build_home_v4(sess, uid, DAY, parallel=True)
    assert par == serial
    assert tuple(par) == rh.HOME_V4_SECTIONS  # order kept
    assert par["errors"] == []


def test_fast_plus_slow_equals_old_payload_golden(sess):
    uid = uuid.uuid4()
    whole = rh.build_home_v4(sess, uid, DAY, "all")
    fast = rh.build_home_v4(sess, uid, DAY, "fast")
    slow = rh.build_home_v4(sess, uid, DAY, "slow")
    assert tuple(fast) == rh.HOME_V4_FAST and tuple(slow) == rh.HOME_V4_SLOW
    assert rh.merge_home_parts(fast, slow) == whole
    golden = json.loads(GOLDEN.read_text()) if GOLDEN.exists() else None
    if golden is None:  # first run records the serial (pre-change) shape
        GOLDEN.write_text(json.dumps(rh.build_home_v4(sess, uid, DAY, parallel=False), indent=1, sort_keys=True, default=str))
        golden = json.loads(GOLDEN.read_text())
    assert json.loads(json.dumps(whole, default=str)) == golden


def test_failed_section_reported_in_its_part(sess, monkeypatch):
    monkeypatch.setattr(rh, "_v4_run_mix", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    uid = uuid.uuid4()
    fast = rh.build_home_v4(sess, uid, DAY, "fast")
    slow = rh.build_home_v4(sess, uid, DAY, "slow")
    assert fast["errors"] == [] and slow["errors"] == ["run_mix"]
    assert slow["run_mix"] == {}


def test_unknown_part_is_422_and_parts_have_etag(monkeypatch):
    from backend.main import app, resolve_user
    from backend.services import home_cache

    app.dependency_overrides[resolve_user] = lambda: SimpleNamespace(id=uuid.uuid4(), is_admin=False)
    home_cache.invalidate()
    try:
        c = TestClient(app)
        assert c.get("/api/home/revamp?part=nope").status_code == 422
        with patch.object(home_cache, "snapshot_read", return_value={"errors": []}), patch.object(home_cache, "snapshot_write"):
            for part in ("fast", "slow"):
                r = c.get(f"/api/home/revamp?part={part}")
                assert r.status_code == 200
                assert c.get(f"/api/home/revamp?part={part}", headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    finally:
        app.dependency_overrides.clear()
        home_cache.invalidate()
