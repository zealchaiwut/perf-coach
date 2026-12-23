"""#2265: automatic drafting only ever drafts the current week."""
import uuid
from datetime import date

from backend.services import week_draft as wd


class _Q:
    def filter(self, *a, **k): return self
    def count(self): return 0
    def all(self): return []
    def first(self): return None


class _DB:
    def get(self, *a, **k): return None  # no discard marker (#2331)
    def query(self, *a, **k): return _Q()
    def add(self, *a, **k): pass
    def flush(self): pass


def _record(monkeypatch):
    calls = []
    monkeypatch.setattr(wd, "apply_draft", lambda db, uid, ws, **k: calls.append(ws) or {})
    return calls


def test_auto_draft_empty_weeks_current_week_only(monkeypatch):
    calls = _record(monkeypatch)
    done = wd.auto_draft_empty_weeks(_DB(), uuid.uuid4(), today=date(2026, 12, 23))
    assert done == [date(2026, 12, 21)] and calls == [date(2026, 12, 21)]


def test_monday_job_drafts_current_week_only(monkeypatch):
    calls = _record(monkeypatch)
    class U(_DB):
        def query(self, *a, **k):
            q = _Q(); q.all = lambda: [(uuid.uuid4(),)]; return q
    n = wd.auto_draft_all_users(U(), today=date(2026, 12, 28))
    assert calls == [date(2026, 12, 28)] and n == 1


def test_apply_load_plan_does_not_draft():
    import inspect
    from backend.services import v3_load_plan as lp
    assert "auto_draft_empty_weeks" not in inspect.getsource(lp)


def test_draft_the_week_does_not_touch_next_week(monkeypatch):
    calls = _record(monkeypatch)
    monkeypatch.setattr(wd, "week_from_applied", lambda *a, **k: object())
    assert wd.ensure_week_drafted(_DB(), uuid.uuid4(), date(2026, 12, 21)) is True
    assert calls == [date(2026, 12, 21)]
