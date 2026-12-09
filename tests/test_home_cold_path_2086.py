"""#2086 rework: cold Home path memoisation, sync-finish cache drop, Today link."""
import uuid
from pathlib import Path

from backend.services import home_cache, request_memo, sync_jobs

ROOT = Path(__file__).resolve().parent.parent


class _S:
    def __init__(self):
        self.info = {}

    def query(self, *a):  # marks it as session-like
        raise AssertionError


def test_memo_runs_once_inside_scope_and_not_outside():
    calls = []

    @request_memo.memoized("t")
    def f(session, x):
        calls.append(x)
        return {"x": x}

    s = _S()
    f(s, 1); f(s, 1)
    assert len(calls) == 2  # no scope: untouched
    with request_memo.memo_scope(s):
        a = f(s, 2); b = f(s, 2); f(s, 3)
    assert calls.count(2) == 1 and a == b
    a["x"] = 99
    assert s.info == {}  # scope closed


def test_memo_does_not_leak_between_scopes():
    calls = []

    @request_memo.memoized("t2")
    def f(session):
        calls.append(1)
        return 1

    s = _S()
    for _ in range(2):
        with request_memo.memo_scope(s):
            f(s); f(s)
    assert len(calls) == 2


def test_sync_finish_clears_home_cache_for_that_user():
    uid, other = uuid.uuid4(), uuid.uuid4()
    home_cache.invalidate()
    home_cache.get_or_compute(uid, "d", lambda: {"a": 1})
    home_cache.get_or_compute(other, "d", lambda: {"a": 1})
    sync_jobs.start(uid, "strava")
    sync_jobs.mark_success(uid)
    assert home_cache.get_or_compute(uid, "d", lambda: {"a": 2}) == {"a": 2}
    assert home_cache.get_or_compute(other, "d", lambda: {"a": 2}) == {"a": 1}
    home_cache.invalidate()


def test_today_card_link_opens_week_board():
    js = (ROOT / "frontend/js/v3-home.js").read_text()
    assert "/v2/training/plan#v2-plan-week-board" in js
    html = (ROOT / "frontend/pages/v2-training-plan.html").read_text()
    assert 'id="v2-plan-week-board"' in html
