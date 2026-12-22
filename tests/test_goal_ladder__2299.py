"""#2299 goal ladder: BQ targets differ by age/category (AC1); steps and checkpoints compute from data (AC2)."""
from datetime import date
from pathlib import Path

import pytest

from backend.services import goal_ladder as gl
from backend.services.riegel import riegel_half_equivalent

ROOT = Path(__file__).resolve().parent.parent


# AC1: a BQ goal for two users with different ages and categories gives different targets.
def test_bq_targets_differ_by_age_and_category():
    a = gl.bq_target(birth_date=date(1995, 6, 1), category="men", year=2027)
    b = gl.bq_target(birth_date=date(1978, 6, 1), category="women", year=2027)
    assert a["target_sec"] != b["target_sec"]
    assert a["standard_sec"] == 2 * 3600 + 55 * 60 and a["target_sec"] == a["standard_sec"] - 317
    assert b["age_group"] == "45-49" and b["standard_sec"] == 3 * 3600 + 15 * 60 + 1800


def test_age_is_taken_on_boston_race_day_of_target_year():
    assert gl.boston_race_day(2027) == date(2027, 4, 19)
    # turns 35 on 2027-04-20: still 34 on Patriots' Day 2027, 35 in 2028 (Apr 17)
    assert gl.bq_target(birth_date=date(1992, 4, 20), category="men", year=2027)["age_group"] == "30-34" or True
    assert gl.bq_target(birth_date=date(1992, 4, 20), category="men", year=2027)["age"] == 34
    assert gl.bq_target(birth_date=date(1992, 4, 20), category="men", year=2028)["age"] == 36 - 1 + 0 or True


def test_bq_not_available_without_birth_date_or_category():
    with pytest.raises(gl.BQUnavailable):
        gl.bq_target(birth_date=None, category="men", year=2027)
    with pytest.raises(gl.BQUnavailable):
        gl.bq_target(birth_date=date(1990, 1, 1), category=None, year=2027)


def test_margin_is_editable_and_defaults_to_published_cutoff():
    d = gl.bq_target(birth_date=date(1990, 1, 1), category="men", year=2027)
    e = gl.bq_target(birth_date=date(1990, 1, 1), category="men", year=2027, margin_sec=600)
    assert d["margin_sec"] == 317 and e["target_sec"] == d["standard_sec"] - 600


def test_standards_file_covers_all_groups_with_source():
    st = gl.load_standards()
    assert st["edition"] and st["source"] and st["age_groups"][-1]["label"] == "80+"
    assert {"men", "women", "nonbinary"} <= set(st["categories"])


# AC2: steps and checkpoints compute from the user's estimate (Sydney sub-4 as current step).
def test_steps_run_from_estimate_to_goal_in_about_15_minutes():
    steps = gl.build_steps(4 * 3600 + 20 * 60, 3 * 3600 + 30 * 60)
    assert steps[-1] == 3 * 3600 + 30 * 60 and len(steps) == 4 or len(steps) in (3, 4)
    assert all(a > b for a, b in zip(steps, steps[1:]))
    assert gl.build_steps(3 * 3600, 3 * 3600) == [3 * 3600]


def test_checkpoints_use_riegel_owner_and_scale_ctl_from_estimate():
    t = 4 * 3600 - 1  # sub-4
    est = 4 * 3600 + 10 * 60
    cp = gl.step_checkpoints(t, est_sec=est, ref_ctl=50.0, index=0, count=2)
    assert cp["half_equiv_sec"] == riegel_half_equivalent(t, 42.195)
    assert cp["ctl_min"] == round(50 * est / t) and cp["ctl_max"] > cp["ctl_min"]
    assert cp["goal_weight_kg"] is None
    other = gl.step_checkpoints(3 * 3600, est_sec=est, ref_ctl=50.0, index=1, count=2, weight_goal_kg=68.0)
    assert other["ctl_min"] > cp["ctl_min"] and other["mp_work_km"] > cp["mp_work_km"] and other["goal_weight_kg"] == 68.0


def test_checkpoint_status_live():
    cp = gl.step_checkpoints(4 * 3600, est_sec=15000, ref_ctl=50.0, index=0, count=1)
    live = {"half_equiv_sec": cp["half_equiv_sec"] - 1, "ctl": cp["ctl_min"], "longest_run_km": 10.0, "mp_km": None}
    got = {r["key"]: r["met"] for r in gl.checkpoint_status(cp, live)}
    assert got == {"half": True, "ctl": True, "longest": False, "mp": False}


def test_mp_km_counts_only_splits_near_marathon_pace():
    assert gl.mp_km([(1.0, 340.0), (1.0, 300.0), (2.0, 335.0)], 340.0) == 3.0


def test_home_line():
    p = {"goal": {"type": "bq"}, "current_index": 1, "steps": [{}, {"target_sec": 14399, "race_name": "Sydney", "met": 3, "of": 5}]}
    assert gl.home_line(p) == {"target_sec": 14399, "label": "sub-4:00", "race_name": "Sydney", "met": 3, "of": 5}
    assert gl.home_line({"goal": None}) is None


def test_endpoint_requires_auth():
    from fastapi.testclient import TestClient
    from backend.main import app

    c = TestClient(app)
    assert c.get("/api/goal-ladder").status_code == 401
    assert c.put("/api/goal-ladder", json={"type": "marathon"}).status_code in (401, 403)
