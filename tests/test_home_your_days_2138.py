"""#2138 J-2: Home your_days comes from week_view, review_queue and the Season race estimate."""
from __future__ import annotations

from datetime import date, timedelta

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
            pytest.skip("requires_postgres: no schema on the SQLite fallback")
        if u is None:
            pytest.skip("requires a user in the database")
        yield s, u.id, rh.build_home_v4(s, u.id, DAY)["your_days"]


def _g(yd, kind):
    return next((g for g in yd["groups"] if g["kind"] == kind), None)


def test_group_order(ctx):
    _, _, yd = ctx
    kinds = [g["kind"] for g in yd["groups"]]
    order = ["last_done", "to_review", "today", "next_days", "next_week"]
    assert kinds == [k for k in order if k in kinds]
    assert "today" in kinds and "next_week" in kinds


def test_last_done_items_equal_week_board(ctx):
    from backend.services.week_view import week_payload
    from backend.services.weekly_rollup import normalize_week_start

    s, uid, yd = ctx
    g = _g(yd, "last_done")
    if g is None:
        pytest.skip("no done day this week")
    board = week_payload(uid, normalize_week_start(DAY), session=s, today=DAY)
    day = next(d for d in board["days"] if d["date"] == g["date"])
    done = [i for i in day["items"] if i["status"] == "done"]
    assert [i["id"] for i in g["items"]] == [i["id"] for i in done]
    for got, want in zip(g["items"], done):
        assert got["tss"] == want["tss"]
        assert got["run_subtype"] == want["run_subtype"]
        assert got["state"] == want["state"]
        if want["tss"] is not None:
            assert got["tss_label"] == f"{want['tss']} TSS"


def test_to_review_excludes_last_done_and_equals_queue(ctx):
    from backend.services.review_queue import review_queue

    s, uid, yd = ctx
    shown = {i["id"] for i in (_g(yd, "last_done") or {"items": []})["items"]}
    q = [x for x in review_queue(s, uid, DAY) if x["id"] not in shown]
    got = _g(yd, "to_review")["items"]
    assert [x["id"] for x in got] == [x["id"] for x in q]
    for x in got:
        assert {"id", "type", "run_subtype", "session_effort", "type_label"} <= set(x)


def test_tomorrow_race_equals_season_card(ctx):
    from backend.services.race_list import build_race_list

    s, uid, yd = ctx
    g = next((d for d in (_g(yd, "next_days") or {}).get("days", []) if d.get("race")), None)
    if g is None:
        pytest.skip("no race in the next days")
    rid = next(i["race_id"] for i in g["items"] if i.get("race_id"))
    season = {r["id"]: r for r in build_race_list(s, uid, DAY, show_all=True)["upcoming"]}[rid]
    assert g["race"]["estimate"].get("est_sec") == (season["estimate"] or {}).get("est_sec")
    assert g["race"]["panel"]["race_id"] == rid


def test_next_week_drafts_max_three_and_states(ctx):
    _, _, yd = ctx
    items = _g(yd, "next_week")["items"]
    assert len(items) <= 3
    assert all(i["state"] in ("draft", "kept") for i in items)
    assert [i["date"] for i in items] == sorted(i["date"] for i in items)


def test_one_week_view_call_per_week(ctx, monkeypatch):
    from backend.services import week_view as wv

    s, uid, _ = ctx
    calls: list[date] = []
    real = wv.week_view.__wrapped__ if hasattr(wv.week_view, "__wrapped__") else wv.week_view

    def spy(session, user_id, week_start, **kw):
        calls.append(week_start)
        return real(session, user_id, week_start, **kw)

    from backend.services.request_memo import memoized

    memo_spy = memoized("week_view")(spy)
    monkeypatch.setattr(wv, "week_view", memo_spy)
    monkeypatch.setattr(rh, "week_view", memo_spy)
    rh.build_home_v4(s, uid, DAY)
    assert len(calls) == len(set(calls)), calls


def test_your_days_query_ceiling(ctx):
    s, uid, _ = ctx
    n = {"q": 0}

    def _count(*a, **k):
        n["q"] += 1

    event.listen(s.get_bind(), "before_cursor_execute", _count)
    try:
        rh._v4_your_days  # noqa: B018
        from backend.services.request_memo import memo_scope

        with memo_scope(s):
            ws = rh.normalize_week_start(DAY)
            board = rh.week_board(uid, ws, session=s, today=DAY)
            nxt = rh.week_board(uid, ws + timedelta(days=7), session=s, today=DAY)
            base = n["q"]
            rh._v4_your_days(s, uid, board, [], DAY, nxt)
            section = n["q"] - base
    finally:
        event.remove(s.get_bind(), "before_cursor_execute", _count)
    assert section < 60, section
