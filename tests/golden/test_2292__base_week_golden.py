"""#2292 golden: two users with different base targets get different, exact weeks."""
from datetime import date

from backend.services.week_draft import draft_week

WS = date(2027, 3, 29)


def _week(t, pace):
    t = {"kind": "build", "week_no": 3, "weeks_total": 7, **t}
    specs = draft_week(WS, phase="base", threshold_pace=pace, base_week=t, settings={"hours_available": 20}, notes_out=[])
    return [(s["planned_date"].weekday(), s["session_type"], s["structure"].get("variant"), s["structure"]["duration_minutes"])
            for s in specs if s["session_type"] != "rest"]


A = {"run_count": 5, "z2_minutes": 240, "strides_sessions": 2, "strength_sessions": 2}
B = {"run_count": 4, "z2_minutes": 160, "strides_sessions": 1, "strength_sessions": 2}


def test_two_users_different_targets():
    a, b = _week(A, 330), _week(B, 400)
    for wk, t in ((a, A), (b, B)):
        runs = [x for x in wk if x[1] == "run"]
        assert len(runs) == t["run_count"]
        assert abs(sum(x[3] for x in runs) - t["z2_minutes"]) <= 0.05 * t["z2_minutes"]
        assert sum(1 for x in runs if x[2] == "easy_strides") == t["strides_sessions"]
        assert sum(1 for x in wk if x[1] == "strength") == t["strength_sessions"]
    assert a != b


def test_deterministic():
    assert _week(A, 330) == _week(A, 330)
