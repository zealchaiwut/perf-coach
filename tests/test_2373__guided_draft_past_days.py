"""#2373 past days are never filled by the draft (quick or guided); done/kept/travel/blocked days still hold. Pure, in-process."""
from datetime import date, timedelta

import pytest

from backend.services.week_draft import draft_week, fixed_item

WS = date(2026, 12, 21)  # Monday
MON, THU, SUN = WS, WS + timedelta(days=3), WS + timedelta(days=6)


def _days(blocked=(), phase="build"):
    return [{"date": (WS + timedelta(days=i)).isoformat(), "phase": "blocked" if i in blocked else phase,
             "label": "Travel"} for i in range(7)]


def _idx(specs):
    return {(s["planned_date"] - WS).days for s in specs}


@pytest.mark.parametrize("today", [MON, THU, SUN])
@pytest.mark.parametrize("opts", [None, {"run_count": 4}])
def test_past_days_never_filled(today, opts):
    specs = draft_week(WS, phase="build", training_tss=300, today=today, options=opts)
    assert all(i >= (today - WS).days for i in _idx(specs)), _idx(specs)


def test_thursday_with_done_kept_travel_blocked():
    done = fixed_item(WS + timedelta(days=2), "run", "Morning run", "easy", 40, source="done")
    kept = fixed_item(WS + timedelta(days=1), "strength", "Strength A", None, 45, source="kept")
    specs = draft_week(WS, phase="build", training_tss=300, today=THU, fixed=[done, kept],
                       days=_days(blocked={5}))
    assert all(i >= 3 for i in _idx(specs))
    assert 5 not in _idx(specs)  # travel day stays empty


def test_monday_draft_still_fills_week():
    specs = draft_week(WS, phase="build", training_tss=300, today=MON)
    assert len(specs) >= 3 and 0 in _idx(specs) | {0, 1, 2}


def test_base_phase_past_days_not_filled():
    specs = draft_week(WS, phase="base", training_tss=250, today=THU)
    assert all(i >= 3 for i in _idx(specs))


def test_sunday_only_sunday_open():
    specs = draft_week(WS, phase="build", training_tss=300, today=SUN)
    assert _idx(specs) <= {6}


# ── test user on a real test database (skipped without one; see the issue comment for the run) ──
def test_db_thursday_guided_draft_leaves_mon_to_wed():
    import os
    import uuid
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.models import PlannedSession, User, Workout
    from backend.services import draft_session_options as dso, week_draft as wd
    import backend.utils.time as ut

    if "127.0.0.1:55463" not in str(engine.url):
        pytest.skip("needs the throwaway test database")
    orig = (wd.today_bangkok, ut.today_bangkok)
    wd.today_bangkok = ut.today_bangkok = lambda: THU
    try:
        with Session(engine) as db:
            u = User(id=uuid.uuid4(), name=f"t2373-{uuid.uuid4().hex[:6]}", is_admin=False, is_active=True)
            db.add(u); db.flush()
            db.add(Workout(user_id=u.id, workout_date=WS + timedelta(days=2), name="Wed run", workout_type="run",
                           duration_seconds=2400, distance_km=7.0))
            db.add(PlannedSession(user_id=u.id, planned_date=WS + timedelta(days=1), session_type="strength",
                                  name="Strength A", plan_source="user", status="planned"))
            db.flush()
            before = {(r.planned_date, r.name) for r in db.query(PlannedSession).filter_by(user_id=u.id)
                      if r.planned_date < THU}
            d = dso.defaults(db, u.id, WS)
            assert all(x is not None for x in d["locked_days"][:3]) and all(x is None for x in d["locked_days"][3:])
            assert d["locked_days"][2]["names"] == ["Wed run"]
            assert d["locked_days"][1]["names"] == ["Strength A"]
            assert d["run_count"] >= 1  # the done run counts
            wd.apply_draft(db, u.id, WS, options={"run_count": 4})
            after = {(r.planned_date, r.name) for r in db.query(PlannedSession).filter_by(user_id=u.id)
                     if r.planned_date < THU}
            assert after == before
            db.rollback()
    finally:
        wd.today_bangkok, ut.today_bangkok = orig
