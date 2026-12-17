"""#2239 what_now: one server rule. Behaviour tests on the rule and on the bundle (seeded SQLite)."""
import uuid
from datetime import date, datetime, timezone, timedelta
from unittest.mock import patch

import pytest
from sqlalchemy.orm import Session

from backend.models import PlannedSession, Race
from backend.services import mobile_bundle as mb
from backend.services import revamp_home as rh
from backend.services.revamp_home import build_what_now, what_now_rule
from tests import test_2235_bundle_v2 as base
from tests.test_2235_bundle_v2 import MON, TODAY, UID, _light_home, db  # noqa: F401

T = date(2026, 12, 17)


def rule(**kw):
    a = dict(today=T, hour=17, race=None, gym_today=None, review=[], checked_in=True, next_session=None)
    a.update(kw)
    return what_now_rule(**a)


def test_rest_when_nothing():
    r = rule()
    assert r["primary"]["action"] == "rest" and r["then"] == []


def test_next_session_when_nothing_else():
    assert rule(next_session={"name": "Easy"})["primary"]["action"] == "next_session"


def test_check_in_only_in_the_morning():
    assert rule(hour=9, checked_in=False)["primary"]["action"] == "check_in"
    assert rule(hour=11, checked_in=False)["primary"]["action"] == "rest"
    assert rule(hour=9, checked_in=True)["primary"]["action"] == "rest"


def test_review_beats_checkin_and_gym_beats_review():
    q = [{"id": "a"}, {"id": "b"}]
    assert rule(hour=9, checked_in=False, review=q)["primary"]["action"] == "review"
    r = rule(hour=9, checked_in=False, review=q, gym_today={"id": "g"})
    assert r["primary"]["action"] == "start"
    assert [t["action"] for t in r["then"]] == ["review", "check_in"]


def test_race_morning_first_and_then_capped_at_two():
    r = rule(hour=6, race={"id": "r"}, gym_today={"id": "g"}, review=[{"id": "q"}], checked_in=False,
             next_session={"n": 1})
    assert r["primary"]["action"] == "race_morning" and len(r["then"]) == 2


def _race(db_, d):
    with Session(db_) as s:
        s.query(PlannedSession).delete()
        s.commit()
        return build_what_now(s, UID, d, now=datetime(d.year, d.month, d.day, 6, tzinfo=timezone(timedelta(hours=7))),
                              checked_in=True)


def test_bangsaen21_window_sat_18_and_sun_20(db):
    assert _race(db, date(2026, 12, 18))["primary"]["action"] == "race_morning"
    sun = _race(db, date(2026, 12, 20))
    assert sun["primary"]["action"] == "race_morning" and sun["primary"]["race"]["name"] == "Bangsaen21"
    assert _race(db, date(2026, 12, 17))["primary"]["action"] != "race_morning"  # 3 days out


def test_race_window_ends_when_linked(db):
    with Session(db) as s:
        r = s.query(Race).filter(Race.name == "Bangsaen21").one()
        r.workout_id = uuid.uuid4()
        s.commit()
    assert _race(db, date(2026, 12, 20))["primary"]["action"] != "race_morning"


def test_gym_planned_today_starts(db):
    with Session(db) as s:
        g = s.query(PlannedSession).filter(PlannedSession.session_type == "strength").first()
        if g is None:
            pytest.skip("seed has no strength session")
        day = g.planned_date
        g.status, g.matched_workout_id = "planned", None
        s.commit()
        out = build_what_now(s, UID, day, now=datetime(day.year, day.month, day.day, 15, tzinfo=timezone.utc),
                             checked_in=True)
    assert out["primary"]["action"] == "start"


def test_bundle_primary_is_review_on_uat_afternoon(db):  # AC: Thu 17 Dec 17:20 -> Review the run
    with Session(db) as s:
        s.query(PlannedSession).delete()
        s.commit()
        q = mb.review_queue(s, UID, TODAY)
        assert q
        out = build_what_now(s, UID, TODAY, now=datetime(2026, 12, 16, 17, 20, tzinfo=timezone(timedelta(hours=7))),
                             review=q, checked_in=True)
    assert out["primary"]["action"] == "review"
    assert out["primary"]["item"]["name"].startswith("Intervals")


def test_bundle_carries_what_now_and_rules(db):
    b = mb.build_bundle(Session(db), UID, today=TODAY)
    assert b["what_now"]["primary"]["action"]
    assert b["what_now"]["rules"]["checkin_before_hour"] == 11
    assert len(b["what_now"]["then"]) <= 2
