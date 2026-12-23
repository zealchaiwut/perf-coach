"""#2344: the guided-draft defaults. run_count equals the run + long days shown; blocked days carry their label."""
import uuid

from sqlalchemy.orm import Session

from backend.models import User
from backend.services import draft_session_options as dso
from backend.services import week_draft as wd
from tests._sqlite_seed__2128 import make_engine

WK = "2030-12-30"  # a Monday


def _quick(runs_on, long_on, blocked):
    from datetime import date, timedelta
    ws = date.fromisoformat(WK)
    sessions = []
    for i in range(7):
        iso = (ws + timedelta(days=i)).isoformat()
        if i in runs_on or i in long_on:
            sub = "longrun" if i in long_on else "easy"
            sessions.append({"planned_date": iso, "session_type": "run", "name": "r", "structure": {"run_subtype": sub, "duration_minutes": 50}})
    days = [({"phase": "blocked", "label": "Travel"} if i in blocked else {"phase": "build"}) for i in range(7)]
    return {"phase": "build", "training_tss": 300, "sessions": sessions, "days": days}


def _defaults(monkeypatch, quick):
    eng = make_engine()
    uid = uuid.uuid4()
    with Session(eng) as db:
        db.add(User(id=uid, name="t2344", is_active=True))
        db.commit()
        monkeypatch.setattr(wd, "preview_week", lambda *a, **k: quick)
        return dso.defaults(db, uid, __import__("datetime").date.fromisoformat(WK))


def test_run_count_equals_the_run_and_long_days_when_blocked_days_leave_no_room(monkeypatch):
    # Mon-Fri blocked (Travel); only Sat run and Sun long are open: the count is 2, not 3
    d = _defaults(monkeypatch, _quick({5}, {6}, {0, 1, 2, 3, 4}))
    assert d["days"] == ["none"] * 5 + ["run", "long"]
    assert d["run_count"] == 2 == sum(1 for v in d["days"] if v in ("run", "long"))


def test_blocked_days_carry_the_range_label(monkeypatch):
    d = _defaults(monkeypatch, _quick({5}, {6}, {0, 1, 2, 3, 4}))
    assert d["blocked_days"] == ["Travel"] * 5 + [None, None]


def test_run_count_is_three_to_six_when_room(monkeypatch):
    d = _defaults(monkeypatch, _quick({1, 3, 4, 5}, {6}, set()))
    assert d["run_count"] == 5 and d["blocked_days"] == [None] * 7
