"""#2137 J-1: Home v4 assembler returns what the owning functions return. In-process only."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from backend.services import revamp_home as rh

DAY = date(2026, 12, 12)
SRC = Path("backend/services/revamp_home.py").read_text(encoding="utf-8")
V4_SRC = SRC[SRC.index("#2137 Home v4"):]


@pytest.fixture(scope="module")
def ctx():
    from backend.db import engine
    from backend.models import User

    from sqlalchemy.exc import OperationalError

    with Session(engine) as s:
        try:
            u = s.query(User).filter(User.is_active.is_(True)).first()
        except OperationalError:
            pytest.skip("requires_postgres: no schema on the SQLite fallback")
        if u is None:
            pytest.skip("requires a user in the database")
        yield s, u.id, rh.build_home_v4(s, u.id, DAY)


def test_every_section_present(ctx):
    _, _, out = ctx
    assert tuple(out) == rh.HOME_V4_SECTIONS


def test_kpi_week_equals_week_board(ctx):
    from backend.services.week_view import week_payload
    from backend.services.weekly_rollup import normalize_week_start

    s, uid, out = ctx
    board = week_payload(uid, normalize_week_start(DAY), session=s, today=DAY)
    assert out["kpis"]["week"]["totals"] == board["view"]["totals"]


def test_kpi_form_equals_build_form(ctx):
    s, uid, out = ctx
    f = rh.build_form(uid, DAY, None)
    assert (out["kpis"]["fitness"]["value"], out["kpis"]["fatigue"]["value"], out["kpis"]["freshness"]["value"]) == (
        f["ctl"], f["atl"], f["tsb"])


def test_kpi_trend_points_are_snapshot_rows(ctx):
    from backend.services.training_load import get_snapshot_series

    s, uid, out = ctx
    pts = out["kpis"]["fitness"]["trend"]
    assert 0 < len(pts) <= rh.HOME_V4_TREND_WEEKS
    first = date.fromisoformat(pts[0]["date"])
    snap = {r["date"].isoformat(): r for r in get_snapshot_series(str(uid), first, DAY)}
    for p in pts:
        assert snap[p["date"]]["ctl"] == p["value"]


def test_kpi_weight_equals_weight_card(ctx):
    from datetime import timedelta
    from backend.services.body_log_store import _weight_rows
    from backend.services.body_log_weight_card import weight_card_payload

    s, uid, out = ctx
    rows = _weight_rows(s, uid, DAY - timedelta(days=120), DAY)
    assert out["kpis"]["weight"] == weight_card_payload(s, uid, weight_rows=rows, today=DAY)


def test_kpi_race_equals_season_estimate(ctx):
    from backend.services.race_list import build_race_list

    s, uid, out = ctx
    race = out["kpis"]["race"]
    if race is None:
        pytest.skip("no A/B race upcoming")
    season = {r["id"]: r for r in build_race_list(s, uid, DAY, show_all=True)["upcoming"]}[race["id"]]
    assert race["estimate"].get("est_sec") == (season["estimate"] or {}).get("est_sec")
    assert race["days_to_race"] == season["days_to_race"]


def test_signal_radar_equals_status_radar(ctx):
    from backend.services.radar_payload import build_radar

    s, uid, out = ctx
    assert out["signal"]["radar"]["axes"] == build_radar(s, uid, DAY)["axes"]


def test_anchors_equal_status_anchors(ctx):
    from backend.services.axis_strength import get_anchors_view

    s, uid, out = ctx
    assert out["anchors"] == get_anchors_view(s, uid, DAY)


def test_load_balance_equals_acwr_over_same_series(ctx):
    from datetime import timedelta
    from backend.services.acwr import compute_acwr
    from backend.services.training_load import daily_tss_series

    s, uid, out = ctx
    series = [v for _, v in daily_tss_series(str(uid), DAY - timedelta(days=27), DAY)]
    assert out["load_balance"] == compute_acwr(series)


def test_trends_equal_trends_endpoint_payload(ctx):
    from backend.services.revamp_trends import trends_payload

    s, uid, out = ctx
    assert out["trends"]["range"]["weekly_load"] == trends_payload(s, uid, range_key="8w", today=DAY)["weekly_load"]


def test_results_equal_season_completed(ctx):
    from backend.services.race_list import build_race_list

    s, uid, out = ctx
    assert out["results"] == build_race_list(s, uid, DAY)["completed"]


def test_checkin_daily_basics_equals_home_payload_key(ctx):
    from backend.services.body_log_store import body_log_day_payload

    s, uid, out = ctx
    assert out["checkin"]["daily_basics"] == body_log_day_payload(s, uid, DAY)


def test_chips_review_count_equals_review_queue(ctx):
    from backend.services.review_queue import review_queue

    s, uid, out = ctx
    assert out["chips"]["review_count"] == len(review_queue(s, uid, DAY))


def test_query_count_ceiling(ctx):
    from sqlalchemy import event

    s, uid, _ = ctx
    n = {"q": 0}

    def _count(*a, **k):
        n["q"] += 1

    event.listen(s.get_bind(), "before_cursor_execute", _count)
    try:
        rh.build_home_v4(s, uid, DAY)
    finally:
        event.remove(s.get_bind(), "before_cursor_execute", _count)
    assert n["q"] < 400, n["q"]


def test_endpoint_v4_and_default_shape(as_user, ctx):
    from fastapi.testclient import TestClient
    from backend.main import app

    _, uid, _ = ctx
    as_user(uid)
    c = TestClient(app)
    r = c.get("/api/home/revamp?v=4")
    assert r.status_code == 200
    assert tuple(r.json()) == rh.HOME_V4_SECTIONS
    assert "hero" in c.get("/api/home/revamp").json()  # old shape kept until sprint K


def test_no_formula_in_home_v4_code():
    code = "\n".join(l for l in V4_SRC.splitlines() if not l.strip().startswith("#"))
    assert not re.search(r"\b(ewma|exp\(|math\.|numpy|np\.)", code)
    assert not re.search(r"\b(ctl|atl|tsb)\w*\s*[-+*/]\s*\w", code)
    assert not re.search(r"[a-z_]+\s*/\s*[a-z_]+", re.sub(r"\"[^\"]*\"|'[^']*'", "", code).replace("//", ""))
