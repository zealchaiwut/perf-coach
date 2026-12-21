"""#2273 acceptance: execution score, step rules, starting step (no DB, no HTTP)."""
from types import SimpleNamespace as L

import pytest

from backend.services import ladder_state as ls
from backend.services.execution import execution_score

PREFS = {"ftp_w": 300, "threshold_pace_seconds_per_km": 360, "threshold_hr": 150}


def lap(power=None, dur=120, km=0.5, hr=None):
    return L(avg_power=power, duration_seconds=dur, distance_km=km, avg_hr=hr)


# ── execution ──
def test_execution_share_of_reps_within_3pct_power():
    # vo2 band is >= 1.06 x CP = 318 W; 308 W (within 3%) counts, 290 W (easy jog) is not a work rep
    laps = [lap(330), lap(320), lap(310), lap(250), lap(335), lap(300)]
    r = execution_score(laps, PREFS, "vo2", planned_reps=6)
    assert r["basis"] == "power"
    assert r["reps_total"] == 5 and r["reps_on_target"] == 4  # 300 W is a work rep but under -3%
    assert r["execution_pct"] == 80


def test_execution_pace_when_no_power():
    prefs = {"ftp_w": None, "threshold_pace_seconds_per_km": 360, "threshold_hr": None}
    # threshold band: pace 360/1.06=339.6 .. 360 s/km; 0.5 km in 175 s = 350 s/km on target; 380 s/km is 20 s slow
    laps = [lap(dur=175, km=0.5), lap(dur=190, km=0.5)]
    r = execution_score(laps, prefs, "threshold")
    assert r["basis"] == "pace" and r["reps_total"] == 2 and r["reps_on_target"] == 1


def test_execution_none_without_laps_or_hr_only():
    assert execution_score([], PREFS, "vo2") is None
    assert execution_score([lap(hr=150)], {"ftp_w": None, "threshold_pace_seconds_per_km": None,
                                           "threshold_hr": 150}, "vo2") is None


def test_work_done_pct_against_plan():
    r = execution_score([lap(330)] * 4, PREFS, "vo2", planned_reps=8)
    assert r["work_done_pct"] == 50


# ── step rules ──
def rule(**kw):
    kw.setdefault("work_done_pct", 100)
    return ls.step_rule("intervals", kw.pop("current", "I3"), **kw)


def test_step_up():
    r = rule(execution_pct=85, rpe=7, planned_rpe=8)
    assert (r["action"], r["step"]) == ("up", "I4")


def test_no_step_up_below_90_percent_done():
    assert rule(execution_pct=90, work_done_pct=85, rpe=7, planned_rpe=8)["action"] == "repeat"


def test_no_step_up_when_rpe_above_plan():
    assert rule(execution_pct=90, rpe=9, planned_rpe=8)["action"] == "repeat"


def test_repeat_execution_band():
    assert rule(execution_pct=70, rpe=8, planned_rpe=8)["step"] == "I3"


def test_repeat_cut_short():
    assert rule(execution_pct=90, cut_short=True)["action"] == "repeat"


def test_step_back_low_execution():
    r = rule(execution_pct=50, rpe=8, planned_rpe=8)
    assert (r["action"], r["step"]) == ("back", "I2")


def test_step_back_rpe_3_above():
    assert rule(execution_pct=90, rpe=11 - 0, planned_rpe=8)["action"] == "back"


def test_step_back_pain():
    assert rule(execution_pct=90, rpe=7, planned_rpe=8, pain=True)["step"] == "I2"


def test_back_never_below_first_step():
    assert rule(current="I1", execution_pct=10)["step"] == "I1"


def test_deload_one_step_back_fewer_reps():
    r = rule(deload=True, execution_pct=95)
    assert r["step"] == "I2" and r["fewer_reps"]


def test_break_over_10_days_two_back():
    assert rule(current="I4", days_since_run=11, execution_pct=95)["step"] == "I2"
    assert rule(current="I4", days_since_run=10, execution_pct=95, rpe=7, planned_rpe=8)["step"] == "I5"


def test_downgraded_type_counts_as_missed_repeat():
    assert rule(downgraded=True, execution_pct=95)["step"] == "I3"


def test_missed_repeats_step():
    assert rule(missed=True)["step"] == "I3"


def test_two_in_a_row_faster_gives_threshold_suggestion():
    fast = {"faster_than_band": True, "rpe": 7, "planned_rpe": 8}
    assert ls.faster_two_in_a_row([fast, fast]) is True
    assert ls.faster_two_in_a_row([fast, {**fast, "faster_than_band": False}]) is False
    assert ls.faster_two_in_a_row([fast, {**fast, "rpe": 9}]) is False
    assert ls.faster_two_in_a_row([fast]) is False
    r = rule(execution_pct=90, rpe=7, planned_rpe=8, faster_in_a_row=True)
    assert r["action"] == "up" and r["threshold_suggestion"] is True
    assert rule(execution_pct=90, rpe=7, planned_rpe=8)["threshold_suggestion"] is False


def test_step_up_caps_at_top():
    assert rule(current="I6", execution_pct=95, rpe=7, planned_rpe=8)["step"] == "I6"


# ── starting step ──
def test_wed_16_dec_8x2min_is_about_i2():
    # 8 x 2 min = 960 s of work at threshold 360 s/km: covers I1 (480 s) and I2 (6x800 m ~ 1590 s)? no: 960 s -> I1,
    # past 1.5x of I1 (720 s) with good execution -> I2
    assert ls.match_step("intervals", 960, 360, 85) == "I2"
    assert ls.match_step("intervals", 960, 360, 40) == "I1"


def test_match_step_no_work_is_first_and_big_work_is_top():
    assert ls.match_step("threshold", 100, 360, None) == "T1"
    assert ls.match_step("threshold", 4000, 360, 90) == "T7"


def test_ladder_state_endpoints_require_session():
    from fastapi.testclient import TestClient
    from backend.main import app

    c = TestClient(app)
    assert c.get("/api/plan/ladder-state").status_code == 401
    assert c.post("/api/plan/ladder-state", json={"slot": "intervals"}).status_code == 401
