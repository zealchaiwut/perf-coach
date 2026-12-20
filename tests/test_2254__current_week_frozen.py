"""#2254 — apply/rebuild never touch the current week; they write from next week on.

In-process, no DB: the session and plan builder are faked.
"""
import uuid
from datetime import date, timedelta
from types import SimpleNamespace

from backend.models import LoadPlanWeek
from backend.services import v3_load_plan as lp

UID = uuid.uuid4()
TODAY = date(2026, 12, 23)  # Wednesday
THIS = lp.monday(TODAY)
NEXT = THIS + timedelta(days=7)
LATER = NEXT + timedelta(days=7)


class _Q:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *a, **k):
        return self

    def all(self):
        return self.rows


class _Sess:
    def __init__(self, rows):
        self.rows, self.added, self.deleted = rows, [], []

    def get(self, *a):
        return None

    def query(self, model):
        return _Q(self.rows)

    def add(self, r):
        if not isinstance(r, LoadPlanWeek):
            return
        self.added.append(r)
        self.rows.append(r)

    def delete(self, r):
        self.deleted.append(r)

    def flush(self):
        pass


def _spec(ws, target):
    return {"week_start": ws, "phase": "build", "training_tss": target, "race_tss": 0,
            "target_tss": target, "planned_km": 40, "ctl_end": 50.0, "phase_label": None}


def _row(ws, target):
    return SimpleNamespace(week_start=ws, target_tss=target, phase="build", training_tss=target,
                           race_tss=0, planned_km=40, ctl_end=50.0, phase_label=None)


def _patch(monkeypatch, weeks):
    monkeypatch.setattr(lp, "plan_from_user", lambda *a, **k: {"weeks": weeks})
    monkeypatch.setattr(lp, "_upsert_snapshot", lambda *a, **k: None)
    monkeypatch.setattr("backend.services.week_draft.auto_draft_empty_weeks", lambda *a, **k: None)


def test_apply_keeps_current_week_and_updates_next(monkeypatch):
    cur, nxt = _row(THIS, 300), _row(NEXT, 310)
    _patch(monkeypatch, [_spec(THIS, 999), _spec(NEXT, 350), _spec(LATER, 360)])
    s = _Sess([cur, nxt])
    lp.apply_load_plan(s, UID, today=TODAY)
    assert cur.target_tss == 300
    assert nxt.target_tss == 350
    assert {r.week_start for r in s.added} == {LATER}


def test_save_settings_changes_next_week_not_this_week(monkeypatch):
    cur, nxt = _row(THIS, 300), _row(NEXT, 310)
    _patch(monkeypatch, [_spec(THIS, 111), _spec(NEXT, 222)])
    s = _Sess([cur, nxt])
    lp.apply_load_plan(s, UID, today=TODAY, draft_settings={"peak_ctl": 70}, persist_settings=True)
    assert (cur.target_tss, nxt.target_tss) == (300, 222)


def test_missing_current_week_is_created_once(monkeypatch):
    _patch(monkeypatch, [_spec(THIS, 280), _spec(NEXT, 290)])
    s = _Sess([])
    lp.apply_load_plan(s, UID, today=TODAY)
    assert {r.week_start for r in s.added} == {THIS, NEXT}


def test_stale_future_weeks_deleted_but_current_never(monkeypatch):
    cur, old_next = _row(THIS, 300), _row(LATER + timedelta(days=7), 100)
    _patch(monkeypatch, [_spec(NEXT, 290)])
    s = _Sess([cur, old_next])
    lp.apply_load_plan(s, UID, today=TODAY)
    assert s.deleted == [old_next]


def test_rebuild_compares_against_stored_and_leaves_current_week(monkeypatch):
    cur = _row(THIS, 300)
    calls = []
    monkeypatch.setattr(lp, "_live_ctl", lambda *a, **k: 55.0)
    monkeypatch.setattr(lp, "plan_from_user", lambda *a, **k: {"weeks": [_spec(THIS, 999)]})
    monkeypatch.setattr(lp, "week_from_applied", lambda *a, **k: {"ctl_end": 50.0})
    monkeypatch.setattr(lp, "apply_load_plan", lambda *a, **k: calls.append(1))
    # plan ctl_end 50 vs stored 50 -> no rebuild
    assert lp.rebuild_if_ctl_moved(_Sess([cur]), UID, today=TODAY) is False
    monkeypatch.setattr(lp, "week_from_applied", lambda *a, **k: {"ctl_end": 45.0})
    assert lp.rebuild_if_ctl_moved(_Sess([cur]), UID, today=TODAY) is True
    assert cur.target_tss == 300
