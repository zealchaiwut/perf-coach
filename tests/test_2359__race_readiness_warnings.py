"""#2359 (BB-6) readiness window, warning choices, races nearby (Set all / Undo / Dismiss), temperature ask, Home block.

Pure tests need no database. DB tests use a throwaway test user only and never touch the owner's data.
"""
import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.services import race_warning_actions as rwa

TODAY = date(2027, 1, 10)


def R(i, d, pri="A", km=21.1, rpe=None, name=None, status="planned", goal=None):
    return {"id": f"r{i}", "name": name or f"Race {i}", "race_date": d, "distance_km": km, "priority": pri, "planned_rpe": rpe,
            "goal_time_seconds": goal, "actual_time_seconds": None, "status": status}


# AC: readiness row shows from 10 weeks before an A race, 4 before a B, 1 before a C
@pytest.mark.parametrize("pri,weeks", [("A", 10), ("B", 4), ("C", 1)])
def test_window_edges(pri, weeks):
    inside = R(1, TODAY + timedelta(days=weeks * 7), pri)
    outside = R(2, TODAY + timedelta(days=weeks * 7 + 1), pri)
    assert rwa.readiness_window(inside, TODAY)["show"] is True
    assert rwa.readiness_window(outside, TODAY)["show"] is False


def test_window_not_for_past_or_done_races():
    assert rwa.readiness_window(R(1, TODAY - timedelta(days=1)), TODAY)["show"] is False
    assert rwa.readiness_window(R(2, TODAY + timedelta(days=5), status="done"), TODAY)["show"] is False


# AC: the easier goal comes from the backend; second choice offers 2 easier weeks after the marathon
def test_easier_goal_is_slower_whole_minutes():
    g = 4 * 3600
    e = rwa.easier_goal_seconds(g)
    assert e > g and e % 60 == 0
    assert rwa.easier_goal_seconds(None) is None


def test_choices_have_three_answers_and_recovery_offer_names_the_marathon():
    from backend.services import race_warnings as rw

    mar = R(1, TODAY, "A", 42.2, name="Bangsaen42")
    new = R(2, TODAY + timedelta(days=35), "A", 21.1, name="Adda Half", goal=7200)
    new["id"] = None
    warns = rw.warnings_for(new, [mar])
    assert rw.worst_level(warns) == "red"
    ch = rwa.choices_for(new, warns, [mar])
    assert [ch[k]["label"] for k in ("make_b", "easier", "keep")] == ["Make it a B race", "Keep A, with an easier goal", "Keep A as it is"]
    assert ch["make_b"]["priority"] == "B" and ch["easier"]["goal_time_seconds"] > 7200
    off = ch["easier"]["recovery_offer"]
    assert off["race_id"] == "r1" and off["recovery_days"] == 14 and "Bangsaen42" in off["text"]
    tl = rwa.timeline(new, warns, [mar])
    assert [t["name"] for t in tl] == ["Bangsaen42", "Adda Half"] and tl[1]["days_after_previous"] == 35


def test_no_choices_without_warnings():
    assert rwa.choices_for(R(1, TODAY), [], []) is None


def test_signature_changes_when_a_near_race_changes():
    a = R(1, TODAY + timedelta(days=50))
    n1 = [R(2, TODAY + timedelta(days=20), "C", rpe=8)]
    n2 = [R(2, TODAY + timedelta(days=20), "C", rpe=6)]
    assert rwa.signature(a, n1) != rwa.signature(a, n2)
    assert rwa.signature(a, n1) == rwa.signature(a, [dict(n1[0])])


# ── Database (throwaway test user) ───────────────────────────────────────────

@pytest.fixture
def env():
    from sqlalchemy import text
    from sqlalchemy.orm import Session
    from backend.db import engine

    try:
        with Session(engine) as s:
            s.execute(text("select 1 from race_readiness_records limit 1"))
    except Exception:
        pytest.skip("no database with the BB-4 schema")
    from backend.models import User

    uid = uuid.uuid4()
    with Session(engine) as s:
        s.add(User(id=uid, name=f"t2359-{uid.hex[:8]}"))
        s.commit()
    from backend import main
    from backend.auth import resolve_user

    class U:
        id = uid
        is_admin = False

    main.app.dependency_overrides[resolve_user] = lambda: U()
    yield TestClient(main.app), uid, engine
    main.app.dependency_overrides.pop(resolve_user, None)
    with Session(engine) as s:
        s.execute(text("delete from users where id = :i"), {"i": uid})
        s.commit()


def add_race(engine, uid, name, d, km, pri, **kw):
    from sqlalchemy.orm import Session
    from backend.models import Race

    with Session(engine) as s:
        r = Race(user_id=uid, name=name, race_date=d, distance_km=km, priority=pri, **kw)
        s.add(r)
        s.commit()
        return str(r.id)


def races_of(engine, uid):
    from sqlalchemy.orm import Session
    from backend.models import Race

    with Session(engine) as s:
        return {r.name: r for r in s.query(Race).filter(Race.user_id == uid).all()}


def d_(n):
    return (date.today() + timedelta(days=n))


# AC: an A race 35 days after a marathon shows red and saves with each of the three choices
@pytest.mark.parametrize("choice", ["make_b", "easier", "keep"])
def test_a_race_35_days_after_marathon_is_red_and_saves_with_each_choice(env, choice, monkeypatch):
    from datetime import datetime, timedelta as td, timezone

    from backend.services import race_guard

    # The 30 s freeze after a create is existing behaviour; use its clock seam so the test does not wait.
    monkeypatch.setattr(race_guard, "now", lambda: datetime.now(timezone.utc) + td(minutes=5))
    c, uid, engine = env
    add_race(engine, uid, "Marathon", d_(60), 42.2, "A")
    body = {"name": "Half", "date": d_(95).isoformat(), "distance_km": 21.1, "priority": "A", "goal_time_seconds": 7200}
    chk = c.post("/api/race-warnings", json=body).json()
    assert chk["level"] == "red" and chk["warnings"][0]["rule"] == "marathon_before_a"
    opts = chk["choices"]
    assert set(opts) == {"make_b", "easier", "keep"}
    pick = opts[choice]
    save = {**body, "priority": pick["priority"], "race_date": body["date"]}
    if choice == "easier":
        save["goal_time_seconds"] = pick["goal_time_seconds"]
    r = c.post("/api/races", json=save)
    assert r.status_code in (200, 201), r.text
    saved = races_of(engine, uid)["Half"]
    assert saved.priority == pick["priority"]
    if choice == "easier":
        assert saved.goal_time_seconds > 7200
    if choice == "keep":
        assert any(w["level"] == "red" for w in r.json()["warnings"])  # the warning stays on the race


# AC: Set all changes only planned C races, Undo restores them
def test_set_all_changes_only_planned_c_races_and_undo_restores(env):
    c, uid, engine = env
    a = add_race(engine, uid, "Osaka", d_(60), 42.2, "A", planned_rpe=9)
    add_race(engine, uid, "C hard", d_(20), 21.1, "C", planned_rpe=8)
    add_race(engine, uid, "C hard2", d_(30), 21.1, "C", planned_rpe=7)
    add_race(engine, uid, "B half", d_(40), 21.1, "B", planned_rpe=8)
    add_race(engine, uid, "C done", d_(10), 21.1, "C", planned_rpe=8, status="done")
    card = c.get(f"/api/races/{a}/nearby").json()["card"]
    assert card["count"] == 4 and card["can_set_all"] is True and card["can_undo"] is False
    out = c.post(f"/api/races/{a}/nearby/set-all").json()
    assert len(out["changed"]) == 2
    r = races_of(engine, uid)
    assert (r["C hard"].planned_rpe, r["C hard2"].planned_rpe) == (6, 6)
    assert (r["B half"].planned_rpe, r["C done"].planned_rpe, r["Osaka"].planned_rpe) == (8, 8, 9)
    assert c.get(f"/api/races/{a}/nearby").json()["card"]["can_undo"] is True
    c.post(f"/api/races/{a}/nearby/undo")
    r = races_of(engine, uid)
    assert (r["C hard"].planned_rpe, r["C hard2"].planned_rpe) == (8, 7)
    assert c.get(f"/api/races/{a}/nearby").json()["card"]["can_undo"] is False


# AC: Dismiss stays after a reload (a new request), until the races change
def test_dismiss_is_remembered_until_races_change(env):
    c, uid, engine = env
    a = add_race(engine, uid, "Osaka", d_(60), 42.2, "A")
    for i, n in enumerate((20, 30, 40)):
        add_race(engine, uid, f"H{i}", d_(n), 21.1, "C", planned_rpe=8)
    assert c.get(f"/api/races/{a}/nearby").json()["card"] is not None
    c.post(f"/api/races/{a}/nearby/dismiss")
    assert c.get(f"/api/races/{a}/nearby").json()["card"] is None
    assert c.get(f"/api/races/{a}/nearby").json()["card"] is None  # reload
    rid = str(races_of(engine, uid)["H0"].id)
    assert c.patch(f"/api/races/{rid}", json={"planned_rpe": 6}).status_code == 200
    assert c.get(f"/api/races/{a}/nearby").json()["card"] is not None


def test_nearby_other_users_race_is_404(env):
    c, uid, engine = env
    assert c.get(f"/api/races/{uuid.uuid4()}/nearby").status_code == 404
    assert c.post(f"/api/races/{uuid.uuid4()}/nearby/set-all").status_code == 404
    assert c.get("/api/races/not-a-uuid/nearby").status_code == 400


# AC: ask for the temperature once, it can be skipped
def test_temperature_asked_once_and_can_be_skipped_or_saved(env):
    c, uid, engine = env
    done = add_race(engine, uid, "Past", d_(-10), 21.1, "B", status="done", actual_time_seconds=7000)
    assert c.get(f"/api/races/{done}/readiness-record").json()["ask_temperature"] is True
    assert c.post(f"/api/races/{done}/result-temperature", json={}).status_code == 422
    assert c.post(f"/api/races/{done}/result-temperature", json={"skip": True}).status_code == 200
    assert c.get(f"/api/races/{done}/readiness-record").json()["ask_temperature"] is False
    other = add_race(engine, uid, "Past2", d_(-20), 21.1, "B", status="done", actual_time_seconds=7000)
    assert c.post(f"/api/races/{other}/result-temperature", json={"temperature_c": 27.5}).status_code == 200
    rec = c.get(f"/api/races/{other}/readiness-record").json()
    assert rec["ask_temperature"] is False and rec["result"]["temperature_c"] == 27.5


# AC: compare has a picker for the other race
def test_compare_lists_other_races_for_the_picker(env):
    c, uid, engine = env
    a = add_race(engine, uid, "A1", d_(-10), 21.1, "B", status="done", actual_time_seconds=7000)
    b = add_race(engine, uid, "A0", d_(-300), 21.1, "B", status="done", actual_time_seconds=7200)
    out = c.get(f"/api/races/{a}/compare?other={b}").json()
    assert [o["id"] for o in out["options"]] == [b] and out["rows"]


# AC: Home ready block only inside a readiness window
def test_home_ready_block_only_in_window(env):
    from sqlalchemy.orm import Session

    c, uid, engine = env
    with Session(engine) as s:
        assert rwa.home_ready_block(s, uid, date.today()) is None
        add_race(engine, uid, "Far", d_(200), 42.2, "A")
        assert rwa.home_ready_block(s, uid, date.today()) is None
    add_race(engine, uid, "Near", d_(50), 42.2, "A")
    with Session(engine) as s:
        b = rwa.home_ready_block(s, uid, date.today())
    assert b["race_name"] == "Near" and len(b["checks"]) == 5 and b["href"].startswith("/v2/performance?tab=season")


def test_load_card_carries_ready_block_or_none():
    from backend.services import home_kpi_lines as hk

    assert hk.load_card({}, [], {}, None)["ready"] is None
    assert hk.load_card({}, [], {}, None, {"race_name": "x"})["ready"]["race_name"] == "x"
