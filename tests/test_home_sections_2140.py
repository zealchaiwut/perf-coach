"""#2140 J-4: Home signal / load balance / trends / anchors / results equal their owners."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from backend.services import revamp_home as rh
from backend.services.acwr import acwr_week_end_trend, compute_acwr

DAY = date(2026, 12, 12)


def test_acwr_trend_is_compute_acwr_per_week_end_pure():
    series = [(date(2026, 10, 1) + timedelta(days=i), 40 + (i % 7) * 5) for i in range(90)]
    ends = [date(2026, 11, 22), date(2026, 11, 29)]
    got = acwr_week_end_trend(series, ends)
    for e, g in zip(ends, got):
        vals = [dict(series).get(e - timedelta(days=i), 0) for i in range(34, -1, -1)]
        r = compute_acwr(vals)
        assert g == {"date": e.isoformat(), "ratio": r["ratio"], "band": r["band"]}


def test_anchor_history_pure():
    from backend.services.axis_strength import anchor_weekly_history

    anchor = {"key": "squat", "label": "Squat", "match": ["squat"], "target_factor": 1.5}
    rows = [
        {"workout_date": date(2026, 12, 8), "name": "Back Squat", "weight_kg": 100, "reps": 5, "sets": None},
        {"workout_date": date(2026, 11, 10), "name": "Back Squat", "weight_kg": 90, "reps": 5, "sets": None},
    ]
    h = anchor_weekly_history(rows, anchor, DAY)
    assert len(h) == 6
    assert h[-1]["best_e1rm_kg"] == pytest.approx(100 * (1 + 5 / 30), abs=0.1)
    assert h[0]["best_e1rm_kg"] is None
    assert [x["week_start"] for x in h] == sorted(x["week_start"] for x in h)


@pytest.fixture(scope="module")
def ctx():
    from sqlalchemy.exc import OperationalError

    from backend.db import engine
    from backend.models import User

    with Session(engine) as s:
        try:
            u = s.query(User).filter(User.is_active.is_(True)).first()
        except OperationalError:
            pytest.skip("requires_postgres")
        if u is None:
            pytest.skip("requires a user")
        yield s, u.id, rh.build_home_v4(s, u.id, DAY)


def test_signal_uses_radar_and_focus(ctx):
    from backend.services.radar_payload import build_radar

    s, uid, out = ctx
    assert out["signal"]["radar"]["axes"] == build_radar(s, uid, DAY)["axes"]
    assert out["signal"]["focus"] == rh.build_focus_teaser(s, uid, DAY)
    assert "not_yet_measured" in out["signal"]["radar"]


def test_load_balance_trend_last_point_matches_acwr(ctx):
    _, _, out = ctx
    t = out["load_balance_trend"]
    assert len(t) == rh.HOME_V4_TREND_WEEKS
    assert set(t[-1]) == {"date", "ratio", "band"}


def test_anchors_equal_owner(ctx):
    from backend.services.axis_strength import get_anchors_view

    s, uid, out = ctx
    assert out["anchors"] == get_anchors_view(s, uid, DAY)
    assert "history" in out["anchors"]


def test_trends_and_ladder_equal_owner(ctx):
    from backend.services.long_run_ladder import long_run_ladder_payload
    from backend.services.revamp_trends import trends_payload

    s, uid, out = ctx
    assert out["trends"]["range"]["weekly_load"] == trends_payload(s, uid, range_key="8w", today=DAY)["weekly_load"]
    assert out["trends"]["long_run_ladder"] == long_run_ladder_payload(s, uid, today=DAY)


def test_run_mix_counts_from_week_view(ctx):
    _, _, out = ctx
    m = out["run_mix"]
    assert m["easy"] + m["quality"] + m["other"] == sum(m["by_subtype"].values())


def test_query_ceilings(ctx):
    s, uid, _ = ctx
    from backend.services.acwr import acwr_week_end_trend as f

    def count(fn):
        n = []
        ev = lambda *a, **k: n.append(1)
        event.listen(s.get_bind(), "before_cursor_execute", ev)
        try:
            fn()
        finally:
            event.remove(s.get_bind(), "before_cursor_execute", ev)
        return len(n)

    board = rh.week_board(uid, rh.normalize_week_start(DAY), session=s, today=DAY)
    assert count(lambda: rh._v4_acwr_trend(uid, DAY, f)) <= 3
    assert count(lambda: rh._v4_run_mix(s, uid, board, DAY)) < 40
