"""#2098 plan vs done: thresholds, moved, instead-of, missed, sections."""
from datetime import date
from types import SimpleNamespace as NS

import pytest

from backend.services import plan_vs_done as pvd
from backend.services.week_view import build_week_view

WS = date(2026, 12, 14)  # Mon (board week 14-20 Dec)
SUN = date(2026, 12, 20)


def plan(i, d, mins=35, typ="run", status="planned", wid=None, swapped=False, name="Easy", blocks=None):
    st = {"blocks": blocks or [{"duration_min": mins}]}
    return NS(id=i, planned_date=d, status=status, plan_source="coach", matched_workout_id=wid, name=name,
              session_type=typ, created_at=None, match_swapped=swapped, structure=st, session_v2=None,
              skip_reason=None)


def wk(i, d, secs=2100, km=5.0, tss=30, typ="run"):
    return NS(id=i, workout_date=d, start_time=None, tss=tss, distance_km=km, name=f"w{i}",
              workout_type=typ, duration_seconds=secs)


# thresholds -----------------------------------------------------------------
@pytest.mark.parametrize("share,state,pct", [
    (1.0, "done", None), (0.80, "done", None), (0.7999, "partial", 80),
    (0.58, "partial", 58), (0.30, "partial", 30), (0.2999, "unplanned", 30), (0.0, "unplanned", 0),
])
def test_thresholds(share, state, pct):
    assert pvd.state_for_share(share) == (state, pct)


def test_share_from_duration_distance_and_sets():
    p = plan("p", WS, mins=60)
    assert pvd.share_of_plan(p, wk("w", WS, secs=2100)) == pytest.approx(0.5833, abs=1e-3)
    d = plan("d", WS)
    d.structure = {"distance_km": 16}
    assert pvd.share_of_plan(d, wk("w", WS, km=8)) == 0.5
    s = plan("s", WS, typ="strength")
    s.structure = {"exercises": [{"name": "Squat", "sets": 4, "reps": 5, "weight_kg": 70}]}
    assert pvd.share_of_plan(s, wk("w", WS, typ="strength"), [{"reps": 5, "kg": 70}] * 3) == 0.75


def test_card_partial_58_percent():
    p = plan("p", date(2026, 12, 17), mins=60, wid="w", name="Tempo")
    w = wk("w", date(2026, 12, 17), secs=2100)
    v = build_week_view([p], [w], WS, SUN)
    thu = v["days"][3]
    assert thu["cards"][0]["state"] == "partial" and thu["cards"][0]["percent"] == 58


# moved ------------------------------------------------------------------------
def test_moved_sits_on_done_date_with_ghost_on_plan_day():
    p = plan("p", date(2026, 12, 15), wid="w")
    w = wk("w", date(2026, 12, 16), secs=2280)
    v = build_week_view([p], [w], WS, SUN)
    tue, wed = v["days"][1], v["days"][2]
    assert [c["workout_id"] for c in wed["cards"]] == ["w"]
    assert wed["cards"][0]["moved_from"]["label"] == "Tue 15 Dec"
    assert not [c for c in tue["cards"] if c["workout_id"]]
    assert tue["ghosts"][0]["label"] == "done Wed \u21b6"


# instead of -------------------------------------------------------------------
def test_instead_of_replaced_not_missed():
    p = plan("p", date(2026, 12, 19), mins=100, wid="w", swapped=True, name="Long run")
    w = wk("w", date(2026, 12, 19), secs=3720, km=10.2)
    v = build_week_view([p], [w], WS, SUN)
    sat = v["days"][5]
    assert sat["cards"][0]["state"] == "instead_of"
    assert sat["cards"][0]["instead_of"]["name"] == "Long run"
    assert sat["state"] != "missed"


# missed -----------------------------------------------------------------------
def test_missed_only_after_day_ends():
    p = plan("p", date(2026, 12, 18), typ="plyo", mins=25)
    on_day = build_week_view([p], [], WS, date(2026, 12, 18))["days"][4]
    assert on_day["cards"] == [] and on_day["state"] == "today"
    next_day = build_week_view([p], [], WS, date(2026, 12, 19))["days"][4]
    assert next_day["cards"][0]["state"] == "missed" and next_day["state"] == "missed"


def test_rest_day_never_missed():
    r = plan("r", date(2026, 12, 18), typ="rest")
    v = build_week_view([r], [], WS, SUN)
    assert all(d["state"] != "missed" and not d["cards"] for d in v["days"])


# matcher ----------------------------------------------------------------------
def test_matcher_leaves_plan_open_under_30_percent():
    p = plan("p", WS, mins=60)
    assert pvd.share_of_plan(p, wk("w", WS, secs=600)) < pvd.PARTIAL_MIN


# sections ---------------------------------------------------------------------
def lap(i, secs, km, hr):
    return NS(split_index=i, duration_seconds=secs, elapsed_time_seconds=secs, distance_km=km, avg_hr=hr)


def test_run_sections_split_by_plan_durations():
    p = plan("p", WS, blocks=[{"name": "Warm-up", "duration_min": 15}, {"name": "Rep", "duration_min": 10, "repeat": 2}])
    laps = [lap(0, 860, 2.5, 120), lap(1, 600, 1.7, 160), lap(2, 300, 0.8, 150)]
    out = pvd.run_section_summaries(p, laps)
    assert [s["name"] for s in out] == ["Warm-up", "Rep 1", "Rep 2"]
    assert out[0]["elapsed"] == "0:14:20" and out[0]["under_plan"] is True
    assert out[1]["avg_pace"] == "5:53 /km" and out[1]["under_plan"] is False
    assert out[2]["under_plan"] is True and out[2]["avg_hr"] == 150


def test_strength_sections_under_plan():
    p = plan("s", WS, typ="strength")
    p.structure = {"exercises": [{"name": "Squat", "sets": 2, "reps": 5, "weight_kg": 70}]}
    out = pvd.strength_section_summaries(p, [{"reps": 5, "kg": 70}, {"reps": 4, "kg": 70}])
    assert [o["under_plan"] for o in out] == [False, True]
    assert pvd.strength_section_summaries(p, [{"reps": 5, "kg": 60}])[0]["under_plan"] is True


def test_formats():
    assert pvd.day_label(date(2026, 12, 10)) == "Thu 10 Dec"
    assert pvd.fmt_pace(476) == "7:56 /km"


def test_afternoon_run_sits_on_thu_10_dec_bangkok():
    from datetime import datetime, timezone
    w = wk("w", date(2026, 12, 10), secs=3000)
    w.start_time = datetime(2026, 12, 10, 8, 30, tzinfo=timezone.utc)  # 15:30 Bangkok
    v = build_week_view([], [w], date(2026, 12, 7), date(2026, 12, 10))
    assert [c["workout_id"] for c in v["days"][3]["cards"]] == ["w"]
