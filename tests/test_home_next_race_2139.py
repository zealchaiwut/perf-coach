"""#2139 J-3: Home next_race equals what Season (build_race_list) returns."""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from backend.services import revamp_home as rh

DAY = date(2026, 12, 12)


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
        yield s, u.id, rh.build_home_v4(s, u.id, DAY)["next_race"]


def test_matches_season(ctx):
    from backend.services.race_list import build_race_list

    s, uid, card = ctx
    if not card.get("available"):
        pytest.skip("no A/B race")
    row = next(r for r in build_race_list(s, uid, DAY, show_all=True)["upcoming"] if r["id"] == card["id"])
    assert card["days_to_race"] == row["days_to_race"]
    assert card["estimate"] == row["estimate"]
    assert card["goal_sec"] == row["goal_sec"]
    assert card["goal_gap_sec"] == row["goal_gap_sec"]
    assert card["priority"] in ("A", "B")


def test_season_line_ends_at_a_race(ctx):
    _, _, card = ctx
    if not card.get("available"):
        pytest.skip("no A/B race")
    line = card["season_line"]
    assert line and all("days_to_race" in r for r in line)
    assert [r["days_to_race"] for r in line] == sorted(r["days_to_race"] for r in line)
    assert all(r["priority"] != "A" for r in line[:-1])


def test_splits_every_5km_end_on_goal():
    sp = rh.race_goal_splits(7200, 21.0975, 341)
    assert [s["km"] for s in sp] == [5, 5, 5, 5, 1.0975]
    assert sp[-1]["cumulative_sec"] == 7200
    assert sum(s["split_sec"] for s in sp) == 7200
    assert rh.race_goal_splits(None, 21, 300) == []


def test_gap_helpers_pure():
    from backend.services.race_list import _gap_chip

    assert _gap_chip(-126, vs_goal=True)["text"] == "+2:06"


def test_query_ceiling(ctx):
    s, uid, _ = ctx
    n = []
    ev = lambda *a, **k: n.append(1)
    event.listen(s.get_bind(), "before_cursor_execute", ev)
    try:
        rh._v4_next_race(s, uid, DAY, {})
    finally:
        event.remove(s.get_bind(), "before_cursor_execute", ev)
    assert len(n) < 80
