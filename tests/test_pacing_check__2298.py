"""#2298 pacing check: synthetic splits (pure analysis, no HTTP)."""
from types import SimpleNamespace as NS

from backend.services import pacing_check as pc


def split(i, pace, hr=None, power=None, cad=None):
    return NS(split_index=i, distance_km=1, duration_seconds=pace, moving_time_seconds=pace,
              avg_hr=hr, avg_power=power, cadence_spm=cad)


def rows(paces, hrs=None, cads=None):
    hrs = hrs or [None] * len(paces)
    cads = cads or [None] * len(paces)
    return pc._km_rows([split(i, p, h, None, c) for i, (p, h, c) in enumerate(zip(paces, hrs, cads))])


PLAN_HR = {"cap_km": 5, "cap_type": "hr", "cap_value": 155, "then_target": 380}
PLAN_PACE = {"cap_km": 5, "cap_type": "pace", "cap_value": 340}


def test_fast_start_fade_and_hr_breach():
    paces = [331, 335, 340, 345, 349, 373, 400, 420, 440, 447]
    hrs = [150, 160, 173, 172, 170, 165, 160, 158, 155, 150]
    a = pc.analyze(rows(paces, hrs), PLAN_HR)
    assert a["start_vs_rest"]["cap"]["pace"] < a["start_vs_rest"]["rest"]["pace"]
    assert a["cap_breaches"]["km"] == [2, 3, 4, 5]
    assert a["cap_breaches"]["peak_hr"] == 173 and a["cap_breaches"]["peak_hr_km"] == 3
    assert a["fade"]["second_vs_first_pct"] > 10
    assert a["fade"]["first_slow_km"] == 7  # first km >10% slower than the first-5 average (340)
    assert "HR 173 at km 3 over the 155 cap" in a["verdict"] and "faded" in a["verdict"]


def test_pace_plan_faster_than_plan():
    a = pc.analyze(rows([330] * 5 + [360] * 5), PLAN_PACE)
    assert a["vs_plan"]["faster_pct"] == round((340 / 330 - 1) * 100, 1)
    assert a["verdict"].startswith("Started 3% faster than plan")
    assert a["cap_breaches"]["km"] == [1, 2, 3, 4, 5]


def test_even_race_has_no_flags():
    a = pc.analyze(rows([340] * 10), PLAN_PACE)
    assert a["cap_breaches"]["km"] == [] and a["walk_breaks"] == []
    assert a["fade"]["first_slow_km"] is None
    assert a["verdict"] == "Even pacing, no cap breaches."


def test_walk_break_needs_swing_both_sides_and_cadence_drop():
    paces = [340, 340, 420, 340, 340, 340]
    assert pc.analyze(rows(paces), None)["walk_breaks"] == [3]
    # cadence present and not dropping -> not a walk break
    assert pc.analyze(rows(paces, cads=[170] * 6), None)["walk_breaks"] == []
    cads = [170, 170, 120, 170, 170, 170]
    assert pc.analyze(rows(paces, cads=cads), None)["walk_breaks"] == [3]
    # gradual slowdown is not a swing from both neighbours
    assert pc.analyze(rows([340, 380, 430, 480, 530, 580]), None)["walk_breaks"] == []


def test_short_run_and_missing_splits():
    assert pc.analyze([], None)["available"] is False
    assert pc.analyze(rows([300]), None)["available"] is False
    assert pc.analyze(rows([300, 310, 320, 330]), None)["available"] is True  # shorter than cap


def test_rows_skip_zero_and_use_moving_time():
    s = [split(0, 300), split(1, 0), NS(split_index=2, distance_km=1, duration_seconds=400, moving_time_seconds=310,
                                        avg_hr=None, avg_power=None, cadence_spm=None)]
    r = pc._km_rows(s)
    assert [x["pace"] for x in r] == [300, 310]


def test_name_matching_ignores_year():
    assert pc._norm_name("Bangsaen Half 2026") == pc._norm_name("bangsaen half 2025")
