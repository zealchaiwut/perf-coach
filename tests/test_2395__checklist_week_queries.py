"""#2395: the check-in checklist reads the week's workouts once, not per day and per item. In-process, SQLite."""
import uuid
from datetime import date, timedelta

from sqlalchemy import event
from sqlalchemy.orm import Session

from backend.models import StrengthSession, User, Workout
from backend.services import checkin_checklist as cc
from tests import _sqlite_seed__2128 as seedmod

DAY = date(2026, 12, 16)  # a Wednesday


def test_exercised_days_matches_per_day_check_and_uses_two_queries():
    eng = seedmod.make_engine()
    uid = uuid.uuid4()
    with Session(eng) as s:
        s.add(User(id=uid, name="t2395"))
        s.add(Workout(id=uuid.uuid4(), user_id=uid, workout_date=DAY - timedelta(days=1), name="Run", workout_type="Run"))
        s.add(StrengthSession(id=uuid.uuid4(), user_id=uid, session_date=DAY + timedelta(days=2)))
        s.commit()
        week = [DAY - timedelta(days=DAY.weekday()) + timedelta(days=i) for i in range(7)]
        seen = []
        event.listen(eng, "before_cursor_execute", lambda *a: seen.append(a[2]))
        got = cc._exercised_days(s, uid, week)
        assert len(seen) == 2
        assert got == {d for d in week if cc._exercised(s, uid, d)} == {DAY - timedelta(days=1), DAY + timedelta(days=2)}
