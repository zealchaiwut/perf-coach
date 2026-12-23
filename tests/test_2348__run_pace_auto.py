"""#2348 Run sections: type minutes or km; the other is worked out from the athlete's average zone pace."""
import uuid
from datetime import date, timedelta

from backend.services import athlete_profile as ap, run_derive as rd
from backend.services.session_schema import validate_and_derive


def ctx(avg=None, goal=None, pace=360):
    return {"thresholds": {"cp": {"value": 297}, "threshold_pace": {"value": pace}},
            "zones": ap.build_zones(297, pace), "goal_pace": {"pace_s_per_km": goal} if goal else None,
            "avg_paces": avg or {}}


def sess(**params):
    kind = params.pop("_kind", "main")
    return {"schema_version": 2, "kind": "run", "slot": "long", "sections": [
        {"type": "run_main", "kind": kind, "name": "Main", "zone": params.pop("_zone", "easy"), "params": params}]}


def d(v2, c):
    return rd.derive_session(v2, c)["sections"][0]


EASY_MID = 360 / 0.4  # placeholder replaced below by real middle
def middle(zone="easy", pace=360):
    return rd.zone_pace(zone, ctx(pace=pace))[0]


def test_minutes_to_km_uses_average_pace():
    c = ctx(avg={"easy": {"pace": 457.0, "runs": 5, "seconds": 9000}})
    p, src = rd.zone_pace("easy", c)
    assert src == "average" and p == 457.0
    s = d(sess(minutes=60), c)
    assert s["km"] == round(3600 / 457.0, 2) and s["minutes"] == 60.0
    assert "your average easy pace, last 8 weeks" in s["pace_note"]


def test_km_to_minutes_and_km_stays_as_typed():
    c = ctx(avg={"easy": {"pace": 457.0, "runs": 5, "seconds": 9000}})
    s = d(sess(distance_km=9), c)
    assert s["km"] == 9.0 and s["minutes"] == round(9 * 457.0 / 60, 1)
    # thresholds change: km unchanged, minutes follow
    s2 = d(sess(distance_km=9), ctx(pace=330))
    assert s2["km"] == 9.0 and s2["minutes"] != s["minutes"]


def test_lean_section_keeps_typed_km():
    lean = rd.lean_section({"kind": "main", "zone": "easy", "params": {"distance_km": 9}})
    assert lean["params"] == {"distance_km": 9}
    lean = rd.lean_section({"kind": "main", "zone": "easy", "params": {"minutes": 30}})
    assert lean["params"] == {"minutes": 30}


def test_too_little_history_uses_range_middle():
    c = ctx()
    p, src = rd.zone_pace("easy", c)
    assert src == "middle"
    assert "middle of your easy range" in d(sess(minutes=30), c)["pace_note"]


def test_race_pace_uses_goal_pace():
    c = ctx(goal=300, avg={"race_pace": {"pace": 400.0, "runs": 9, "seconds": 9999}})
    assert rd.zone_pace("race_pace", c) == (300.0, "race")
    assert d(sess(minutes=10, _zone="race_pace"), c)["km"] == round(600 / 300, 2)


def test_average_clamped_to_zone_range():
    rng = ap.build_zones(297, 360)["steady"]["pace"]
    slow, fast = rng["slow_s_per_km"], rng["fast_s_per_km"]
    c = ctx(avg={"steady": {"pace": slow + 200.0, "runs": 4, "seconds": 5000}})
    assert rd.zone_pace("steady", c)[0] == slow
    c = ctx(avg={"steady": {"pace": fast - 100.0, "runs": 4, "seconds": 5000}})
    assert rd.zone_pace("steady", c)[0] == fast


def test_reps_in_metres_and_seconds_work_both_ways():
    c = ctx()
    p = rd.zone_pace("hard", c)[0]
    a = d(sess(_kind="reps", _zone="hard", rounds=4, work_m=400, rest_s=60), c)
    assert a["work_s"] == round(400 / 1000 * p) and a["work_m"] is None
    b = d(sess(_kind="reps", _zone="hard", rounds=4, work_s=90, rest_s=60), c)
    assert b["work_m"] == round(90 / p * 1000) and b["work_s"] is None


def test_section_seconds_and_estimator_use_same_pace():
    c = ctx(avg={"easy": {"pace": 457.0, "runs": 5, "seconds": 9000}})
    v2 = sess(distance_km=9)
    assert rd.section_seconds(v2["sections"][0], None, c) == 9 * 457.0
    res = validate_and_derive(v2, threshold_pace_s_per_km=360, ctx=c)
    assert res["duration_minutes"] == round(9 * 457.0 / 60)
    assert d(v2, c)["minutes"] == round(9 * 457.0 / 60, 1)


def test_form_switching_stored_field_changes_which_is_auto():
    c = ctx()
    assert d(sess(minutes=45), c)["km"] is not None
    assert d(sess(distance_km=7), c)["minutes"] is not None
