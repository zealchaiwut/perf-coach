"""#2355 weight plan phases that follow the season + daily checklist. Pure unit tests; DB tests use a test user."""
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from backend.services import checkin_checklist as cc
from backend.services import weight_guard as wg
from backend.services import weight_plan as wp

D0 = date(2027, 1, 4)  # a Monday


def days(spec):
    """spec: [(phase, n_days)] -> [(date, phase)]"""
    out, d = [], D0
    for ph, n in spec:
        for _ in range(n):
            out.append((d, ph))
            d += timedelta(days=1)
    return out


def kinds(segs):
    return [(s["kind"], (s["end"] - s["start"]).days + 1) for s in segs]


# AC: phases from the season (travel, recovery, taper, race are Hold; others Lose)
def test_phases_for_season_with_travel_recovery_taper_race():
    segs = wp.segments_from_days(days([("build", 28), ("blocked", 14), ("build", 21), ("peak", 14), ("recovery", 14),
                                       ("build", 28), ("taper", 14), ("race_week", 7)]))
    assert kinds(segs) == [("Lose", 28), ("Hold", 14), ("Lose", 35), ("Hold", 14), ("Lose", 28), ("Hold", 21)]


def test_peak_weeks_before_taper_are_lose_and_guard_agrees():
    assert wg.hold_phase("peak") is False and wg.hold_phase("build") is False and wg.hold_phase("base") is False
    for ph in ("blocked", "recovery", "taper", "race_week"):
        assert wg.hold_phase(ph) is True
    assert wg.week_type("peak") == "build" and wg.week_type("taper") == "maintenance"
    segs = wp.segments_from_days(days([("peak", 14), ("taper", 14), ("race_week", 7)]))
    assert kinds(segs) == [("Lose", 14), ("Hold", 21)]


def test_short_pieces_join_neighbour():
    segs = wp.segments_from_days(days([("build", 28), ("recovery", 7), ("build", 28)]))
    assert kinds(segs) == [("Lose", 63)]
    segs = wp.segments_from_days(days([("recovery", 7), ("build", 28)]))
    assert kinds(segs) == [("Hold", 35)] or kinds(segs) == [("Lose", 35)]
    assert len(segs) == 1


def test_taper_not_absorbed_even_when_short():
    segs = wp.segments_from_days(days([("build", 28), ("taper", 7)]))
    assert kinds(segs) == [("Lose", 28), ("Hold", 7)]


def test_race_moved_two_weeks_moves_phases():
    a = wp.segments_from_days(days([("build", 28), ("taper", 14), ("race_week", 7)]))
    b = wp.segments_from_days(days([("build", 42), ("taper", 14), ("race_week", 7)]))
    assert a[1]["start"] == D0 + timedelta(days=28)
    assert b[1]["start"] == D0 + timedelta(days=42)
    assert (b[1]["start"] - a[1]["start"]).days == 14


def _proj(segs, dph, speed, hi=0.4, warn=None, goal=60.0, start=80.0):
    return wp.project_phases(segs, dph, start, goal, D0, speed, hi, warn)


def test_speed_cap_in_build_and_peak_only():
    dph = dict(days([("build", 14)]))
    segs = wp.segments_from_days(list(dph.items()))
    rows = _proj(segs, dph, 0.5, hi=0.4)  # 0.4% of 80 kg = 0.32 kg/wk < 0.5
    assert rows[0]["speed_capped"] is True
    assert 80 - rows[0]["target_kg"] < 0.5 * 2  # slower than 0.5/wk over two weeks
    assert 80 - rows[0]["target_kg"] == pytest.approx(0.32 * 2, abs=0.1)
    dph = dict(days([("base", 14)]))
    rows = _proj(wp.segments_from_days(list(dph.items())), dph, 0.5, hi=0.4)
    assert rows[0]["speed_capped"] is False and 80 - rows[0]["target_kg"] == pytest.approx(1.0, abs=0.1)


def test_targets_come_from_speed_goal_date_is_a_result():
    dph = dict(days([("build", 28)]))
    segs = wp.segments_from_days(list(dph.items()))
    slow, fast = _proj(segs, dph, 0.25, hi=9)[0], _proj(segs, dph, 0.5, hi=9)[0]
    assert fast["target_kg"] < slow["target_kg"]
    assert slow["target_kg"] == pytest.approx(80 - 0.25 * 4, abs=0.1)


def test_goal_reached_stops_losing():
    dph = dict(days([("build", 28)]))
    rows = _proj(wp.segments_from_days(list(dph.items())), dph, 0.5, hi=9, goal=79.0)
    assert rows[0]["target_kg"] == 79.0


def test_guard_warning_turns_current_lose_into_hold_with_reason():
    dph = dict(days([("build", 28)]))
    segs = wp.segments_from_days(list(dph.items()))
    rows = _proj(segs, dph, 0.4, hi=9, warn={"key": "sleep", "reason": "Poor sleep in your weekly check-in"})
    assert rows[0]["kind"] == "Hold" and rows[0]["reason"] == "Poor sleep in your weekly check-in"
    assert rows[0]["target_kg"] == 80.0
    assert rows[1]["kind"] == "Lose"


def test_goal_below_healthy_weight_refused_plainly():
    assert wp.healthy_min_kg(180) == pytest.approx(59.9, abs=0.1)
    msg = wp.goal_floor_error(180, 55)
    assert msg and "healthy weight" in msg and "kg" in msg
    assert wp.goal_floor_error(180, 75) is None
    assert wp.goal_floor_error(None, 40) is None  # height missing: asked for elsewhere (needs_height)


def test_speed_options_and_default():
    assert wp.SPEEDS == (0.25, 0.4, 0.5) and wp.resolve_speed(None) == 0.4 and wp.resolve_speed(0.9) == 0.4
    assert wp.resolve_speed(0.25) == 0.25


# Messages
def test_message_rise_explained_and_average_decides():
    m = wp.plan_message(avg_7d=79.0, prev_avg_7d=79.4, today_kg=80.0, yesterday_kg=79.4, kind="Lose", target_kg=78,
                        speed=0.4, explain="a long run")
    assert "long run" in m and "normal" in m
    m = wp.plan_message(avg_7d=79.0, prev_avg_7d=79.5, today_kg=80.0, yesterday_kg=79.0, kind="Lose", target_kg=78,
                        speed=0.4, explain=None)
    assert "On track" in m  # one day up never flips the state, the average decides


def test_message_hold_within_one_kg_is_success():
    m = wp.plan_message(avg_7d=76.6, prev_avg_7d=76.5, today_kg=None, yesterday_kg=None, kind="Hold", target_kg=76.0,
                        speed=0.4)
    assert "within 1 kg" in m
    m = wp.plan_message(avg_7d=78.0, prev_avg_7d=76.5, today_kg=None, yesterday_kg=None, kind="Hold", target_kg=76.0,
                        speed=0.4)
    assert "within 1 kg" not in m


# Checklist
def test_items_fixed_list_max_four_default_first_four():
    assert cc.resolve_items(None) == ["exercise", "calories", "protein", "sleep"]
    assert cc.validate_items(["exercise", "calories", "protein", "sleep", "no_soda"]) is not None
    assert cc.validate_items(["pizza"]) is not None
    assert cc.validate_items(["no_soda", "exercise"]) is None
    assert cc.resolve_items(["no_soda", "exercise"]) == ["exercise", "no_soda"]


@pytest.mark.parametrize("kind,load,tomorrow,text_", [
    ("Hold", "long", False, "Ate enough"), ("Hold", "rest", False, "Ate enough"),
    ("Lose", "rest", False, "Small deficit"), ("Lose", "easy", False, "Small deficit"),
    ("Lose", "long", False, "Fuel the run"), ("Lose", "quality", False, "Fuel the run"),
    ("Lose", "race", False, "Fuel the run"), ("Lose", "easy", True, "Fuel the run"),
])
def test_calories_text(kind, load, tomorrow, text_):
    assert cc.calories_text(kind, load, tomorrow) == text_


# DB: test user only
@pytest.fixture
def uid():
    from backend.db import engine

    name = f"t2355_{uuid.uuid4().hex[:8]}"
    with engine.begin() as c:
        i = c.execute(text("INSERT INTO users (name, height_cm) VALUES (:n, 180) RETURNING id"), {"n": name}).scalar()
    yield i
    with engine.begin() as c:
        c.execute(text("DELETE FROM users WHERE id=:i"), {"i": i})


def test_checklist_db_ticks_autotick_week_states_neutral_missed(uid):
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.models import DailyMetric, Workout, Habit

    today = date.today()
    ws = today - timedelta(days=today.weekday())
    with Session(engine) as s:
        # Sleep self-ticks at 7h+, Exercise self-ticks on a logged session
        s.add(DailyMetric(user_id=uid, metric_date=today, sleep_hours=7.5))
        s.add(Workout(user_id=uid, workout_date=today, name="Easy", workout_type="run", run_subtype="easy"))
        s.commit()
        p = cc.checklist_payload(s, uid, today, today, kind="Lose")
        by = {i["key"]: i for i in p["items"]}
        assert by["exercise"]["done"] and by["exercise"]["auto"]
        assert by["sleep"]["done"] and by["sleep"]["auto"]
        assert not by["protein"]["done"]
        assert by["calories"]["text"] == "Small deficit"
        assert len(p["week"]) == 7
        assert {w["state"] for w in p["week"]} <= {"done", "open", "not_done"}
        assert [w["state"] for w in p["week"] if w["date"] == today.isoformat()] == ["open"]
        # manual ticks reuse Habit/HabitLog in section 'checkin'; no second habit system
        cc.set_tick(s, uid, "protein", today, True)
        s.commit()
        p = cc.checklist_payload(s, uid, today, today, kind="Hold")
        assert {i["key"]: i for i in p["items"]}["protein"]["done"]
        assert {i["key"]: i for i in p["items"]}["calories"]["text"] == "Ate enough"
        assert all(h.section == "checkin" for h in s.query(Habit).filter(Habit.user_id == uid).all())
        cc.set_tick(s, uid, "protein", today, False)
        s.commit()
        assert not {i["key"]: i for i in cc.checklist_payload(s, uid, today, today, kind=None)["items"]}["protein"]["done"]


def test_sleep_under_seven_is_a_tap(uid):
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.models import DailyMetric

    today = date.today()
    with Session(engine) as s:
        s.add(DailyMetric(user_id=uid, metric_date=today, sleep_hours=6.5))
        s.commit()
        by = {i["key"]: i for i in cc.checklist_payload(s, uid, today, today, kind=None)["items"]}
        assert not by["sleep"]["done"]
        cc.set_tick(s, uid, "sleep", today, True)
        s.commit()
        by = {i["key"]: i for i in cc.checklist_payload(s, uid, today, today, kind=None)["items"]}
        assert by["sleep"]["done"] and not by["sleep"]["auto"]


def test_no_plan_user_payload_has_no_plan_but_checklist(uid):
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.services.body_log_store import body_log_day_payload

    with Session(engine) as s:
        p = body_log_day_payload(s, uid, date.today())
    assert p["weight_plan"] is None and p["message"] is None
    assert len(p["checklist"]["items"]) == 4 and len(p["checklist"]["week"]) == 7


def test_goal_too_low_refused_via_api(uid, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.auth import resolve_user
    from backend.models import User
    from sqlalchemy.orm import Session
    from backend.db import engine

    with Session(engine) as s:
        u = s.get(User, uid)
        s.expunge(u)
    app.dependency_overrides[resolve_user] = lambda: u
    try:
        c = TestClient(app)
        r = c.post("/api/weight-targets", json={"start_weight_kg": 80, "start_date": date.today().isoformat(),
                                               "target_weight_kg": 50, "target_date": (date.today() + timedelta(days=200)).isoformat()})
        assert r.status_code == 422 and "healthy weight" in r.json()["detail"]
        r = c.patch("/api/body-log", json={"checkin_items": ["exercise", "calories", "protein", "sleep", "no_soda"]})
        assert r.status_code == 422
        r = c.patch("/api/body-log", json={"weight_plan_speed_kg_wk": 0.7})
        assert r.status_code == 422
        r = c.patch("/api/body-log", json={"ticks": {"protein": True}, "checkin_items": ["protein", "exercise"],
                                           "weight_plan_speed_kg_wk": 0.25})
        assert r.status_code == 200
        j = r.json()
        assert [i["key"] for i in j["checklist"]["items"]] == ["exercise", "protein"]
        assert {i["key"]: i for i in j["checklist"]["items"]}["protein"]["done"]
    finally:
        app.dependency_overrides.pop(resolve_user, None)
