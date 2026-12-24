"""#2357 (BB-4) warning rules: one owner, every rule and its edges, both directions, per-user weeks, missing data."""
from datetime import date, timedelta
from pathlib import Path

from backend.services import race_warnings as rw

D0 = date(2027, 5, 1)


def race(i, days, km=21.1, pri="A", rpe=None, goal=None, actual=None, name=None):
    return {"id": f"r{i}", "name": name or f"R{i}", "race_date": D0 + timedelta(days=days), "distance_km": km,
            "priority": pri, "planned_rpe": rpe, "goal_time_seconds": goal, "actual_time_seconds": actual, "status": "planned"}


def rules(w):
    return [x["rule"] for x in w]


# AC: marathon, or any race over 4 hours, within 8 weeks before an A race: red
def test_marathon_within_8_weeks_before_a_is_red():
    a = race(1, 56, 21.1, "A")
    assert "marathon_before_a" in rules(rw.warnings_for(a, [race(2, 0, 42.2, "B")]))
    assert rw.warnings_for(a, [race(2, 0, 42.2, "B")])[0]["level"] == "red"


def test_marathon_edge_56_days_red_57_days_none():
    a = race(1, 57, 21.1, "A")
    assert rules(rw.warnings_for(a, [race(2, 1, 42.2, "B")])) == ["marathon_before_a"]  # 56 days
    assert rules(rw.warnings_for(a, [race(2, 0, 42.2, "B")])) == []                     # 57 days


def test_over_four_hours_counts_like_a_marathon():
    a = race(1, 30, 21.1, "A")
    ultra = race(2, 0, 30.0, "B", goal=4 * 3600 + 1)
    assert "marathon_before_a" in rules(rw.warnings_for(a, [ultra]))
    assert rw.warnings_for(a, [race(2, 0, 30.0, "B", goal=4 * 3600)]) == []  # exactly 4 h is not over


def test_marathon_before_b_race_is_not_red():
    assert "marathon_before_a" not in rules(rw.warnings_for(race(1, 30, 21.1, "B"), [race(2, 0, 42.2, "B")]))


# AC: another A race within 4 weeks before: red
def test_a_before_a_within_4_weeks_is_red_edge():
    a = race(1, 28, 10, "A")
    assert rules(rw.warnings_for(a, [race(2, 0, 10, "A")])) == ["a_before_a"]       # 28 days
    assert rw.warnings_for(a, [race(2, -1, 10, "A")]) == []                         # 29 days


# AC: half marathon raced hard (A or B, or RPE 7+) within 3 weeks before: amber
def test_hard_half_within_3_weeks_is_amber_edge():
    later = race(1, 21, 10, "C", rpe=5)
    assert rules(rw.warnings_for(later, [race(2, 0, 21.1, "B")])) == ["hard_half_before"]   # 21 days
    assert rw.warnings_for(later, [race(2, -1, 21.1, "B")]) == []                          # 22 days
    assert rw.warnings_for(later, [race(2, 0, 21.1, "B")])[0]["level"] == "amber"


def test_half_with_c_rpe7_is_hard_and_c_rpe6_is_not():
    later = race(1, 14, 10, "C", rpe=5)
    assert rules(rw.warnings_for(later, [race(2, 0, 21.1, "C", rpe=7)])) == ["hard_half_before"]
    assert rw.warnings_for(later, [race(2, 0, 21.1, "C", rpe=6)]) == []


def test_non_half_distance_is_not_a_half():
    later = race(1, 14, 10, "C", rpe=5)
    assert rw.warnings_for(later, [race(2, 0, 10, "B")]) == []


# AC: 3 or more races within 8 weeks before: amber
def test_three_races_in_8_weeks_is_amber_and_two_is_not():
    later = race(1, 56, 10, "C", rpe=5)
    others = [race(2, 0, 10, "C", rpe=5), race(3, 20, 10, "C", rpe=5)]
    assert "many_races" not in rules(rw.warnings_for(later, others))
    got = rw.warnings_for(later, others + [race(4, 40, 10, "C", rpe=5)])
    assert "many_races" in rules(got) and got[0]["count"] == 3 and got[0]["level"] == "amber"


def test_count_window_edge_57_days_is_outside():
    later = race(1, 57, 10, "C", rpe=5)
    others = [race(2, 0, 10, "C", rpe=5), race(3, 20, 10, "C", rpe=5), race(4, 40, 10, "C", rpe=5)]
    assert "many_races" not in rules(rw.warnings_for(later, others))


# AC: a C race at RPE 6 or lower, more than 1 week before: no warning by itself
def test_easy_c_race_more_than_a_week_before_gives_no_warning():
    a = race(1, 20, 42.2, "A")
    easy_c_marathon = race(2, 0, 42.2, "C", rpe=6)
    assert rw.warnings_for(a, [easy_c_marathon]) == []
    assert rules(rw.warnings_for(a, [race(2, 14, 42.2, "C", rpe=6)])) == ["marathon_before_a"]  # 6 days: inside the week


def test_easy_c_race_does_not_count_alone_but_hard_c_does():
    a = race(1, 20, 42.2, "A")
    assert rules(rw.warnings_for(a, [race(2, 0, 42.2, "C", rpe=8)])) == ["marathon_before_a"]


# AC: both directions
def test_adding_a_marathon_after_a_planned_a_race_warns_the_same():
    a = race(1, 0, 21.1, "A")
    new_marathon = race(None, 30, 42.2, "B")
    new_marathon["id"] = None
    # the marathon comes AFTER the A race: the A race is not "before" it, so no red for the A race
    assert "marathon_before_a" not in rules(rw.warnings_for(new_marathon, [a]))
    # adding the marathon BEFORE the planned A race gives the same red warning as planning it in the other order
    early = race(None, -40, 42.2, "B"); early["id"] = None
    assert rules(rw.warnings_for(early, [a])) == ["marathon_before_a"]
    assert rules(rw.warnings_for(a, [race(2, -40, 42.2, "B")])) == ["marathon_before_a"]


def test_both_directions_give_the_same_warning_for_a_pair():
    a, m = race(1, 40, 21.1, "A"), race(2, 0, 42.2, "B")
    from_a, from_m = rw.warnings_for(a, [m]), rw.warnings_for(m, [a])
    assert rules(from_a) == rules(from_m) == ["marathon_before_a"]
    assert from_a[0]["text"] == from_m[0]["text"]


def test_new_race_that_tips_a_later_race_into_the_count_rule_warns():
    later = race(1, 56, 10, "C", rpe=5)
    others = [later, race(2, 0, 10, "C", rpe=5), race(3, 20, 10, "C", rpe=5)]
    new = race(9, 40, 10, "C", rpe=5)
    got = rw.warnings_for(new, others)
    tip = [w for w in got if w["rule"] == "many_races"]
    assert tip and tip[0]["level"] == "amber" and "would be one of them" in tip[0]["text"]


# AC: per-user week numbers with defaults
def test_defaults_match_the_ticket():
    assert rw.warn_cfg(None) == {"warn_marathon_weeks": 8, "warn_a_weeks": 4, "warn_half_weeks": 3,
                                 "warn_many_weeks": 8, "warn_many_count": 3, "warn_easy_c_days": 7}


def test_user_weeks_change_the_result():
    a, m = race(1, 70, 21.1, "A"), race(2, 0, 42.2, "B")  # 70 days
    assert rw.warnings_for(a, [m]) == []
    assert rules(rw.warnings_for(a, [m], {"warn_marathon_weeks": 10})) == ["marathon_before_a"]
    assert rw.warnings_for(a, [m], {"warn_marathon_weeks": "junk"}) == []  # unparseable falls back to the default


def test_settings_defaults_live_in_plan_settings():
    from backend.services.v3_load_plan import merge_v3_settings

    s = merge_v3_settings(None)
    for k, v in rw.WARN_DEFAULTS.items():
        assert s[k] == v


# AC: missing data
def test_missing_distance_priority_and_rpe_do_not_crash():
    a = {"id": "a", "name": None, "race_date": "2027-06-01", "distance_km": None, "priority": None}
    b = {"id": "b", "name": "B", "race_date": "2027-05-20", "distance_km": None, "priority": "B", "planned_rpe": None}
    assert rw.warnings_for(a, [b]) == []
    assert rw.warnings_for(a, []) == []


def test_same_day_races_do_not_warn_each_other():
    assert rw.warnings_for(race(1, 0, 21.1, "A"), [race(2, 0, 42.2, "A")]) == []


def test_worst_level_and_sort_red_first():
    a = race(1, 20, 42.2, "A")
    w = rw.warnings_for(a, [race(2, 0, 42.2, "A"), race(3, 5, 21.1, "B")])
    assert w[0]["level"] == "red" and rw.worst_level(w) == "red"
    assert rw.worst_level([]) is None and rw.worst_level([{"level": "amber"}]) == "amber"


# AC: warnings never block a save; crowdingWarning removed from JS
def test_crowding_warning_removed_from_js():
    js = Path("frontend/js/v3-season.js").read_text()
    assert "crowdingWarning" not in js and "Four halves in seven weeks" not in js
    assert "raceWarningsHtml" in js


def test_warning_check_endpoint_returns_warnings_and_never_blocks(monkeypatch):
    """POST /api/race-warnings answers 200 with warnings for an unsaved race (in-process, DB reads stubbed)."""
    import uuid
    from contextlib import contextmanager
    from fastapi.testclient import TestClient
    from backend import main
    from backend.auth import resolve_user

    class U:
        id = uuid.uuid4()

    existing = [race(2, 0, 42.2, "B")]
    existing[0]["id"] = str(uuid.uuid4())
    monkeypatch.setattr(rw, "load_races", lambda session, uid: existing)
    monkeypatch.setattr(main, "_recovery_settings", lambda session, uid: {})

    class FakeSession:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setattr(main, "Session", FakeSession)
    main.app.dependency_overrides[resolve_user] = lambda: U()
    try:
        r = TestClient(main.app).post("/api/race-warnings", json={"date": str(D0 + timedelta(days=30)), "distance_km": 21.1, "priority": "A", "name": "New A"})
        assert r.status_code == 200
        body = r.json()
        assert body["level"] == "red" and body["warnings"][0]["rule"] == "marathon_before_a"
    finally:
        main.app.dependency_overrides.pop(resolve_user, None)
