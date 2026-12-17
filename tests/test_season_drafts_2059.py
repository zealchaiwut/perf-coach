"""Issue #2059: draft planned sessions never count in Season planned figures."""
from datetime import date
from uuid import uuid4

from backend.services import season_overview as so


class _Q:
    def __init__(self, log):
        self.log = log

    def filter(self, *crit):
        self.log.extend(str(c) for c in crit)
        return self

    def order_by(self, *a):
        return self

    def all(self):
        return []


class _Db:
    def __init__(self):
        self.log = []

    def query(self, *_):
        return _Q(self.log)


def _has_draft_filter(log):
    return any("planned_sessions.status !=" in c for c in log)


def test_key_sessions_excludes_drafts():
    db = _Db()
    so._key_sessions(db, uuid4(), date(2026, 12, 7), [])
    assert _has_draft_filter(db.log)


def test_planned_longest_run_excludes_drafts():
    db = _Db()
    so._planned_longest_run(db, uuid4(), date(2026, 12, 1), date(2026, 12, 31))
    assert _has_draft_filter(db.log)
