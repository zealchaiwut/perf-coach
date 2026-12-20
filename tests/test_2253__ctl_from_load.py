"""#2253: projected CTL is the Banister step from planned training_tss."""
from datetime import date

from backend.services.v3_load_plan import _ctl_step_week, build_load_plan, merge_v3_settings
from tests.test_v3_race_tss_season_plan import _fixture_races

SEASON = {"name": "S", "start": date(2026, 11, 30), "end": date(2027, 2, 28)}
TODAY = date(2026, 11, 29)


def _plan(**kw):
    s = merge_v3_settings({"blocked_ranges": [{"start": "2026-12-27", "end": "2027-01-01", "label": "Travel"}], **kw})
    return build_load_plan(SEASON, s, TODAY, ctl=41.0, races=_fixture_races())


def test_ctl_end_equals_banister_step_every_week():
    plan = _plan()
    ctl = 41.0
    for w in plan["weeks"]:
        ctl = _ctl_step_week(ctl, w["training_tss"])
        assert abs(w["ctl_end_raw"] - ctl) <= 0.05, w["week_start"]
        ctl = w["ctl_end_raw"]


def test_unreachable_peak_warns_instead_of_lifting_line():
    plan = _plan(peak_ctl=120, max_ramp_ctl=2.0)
    assert plan["warning"] and "not reachable" in plan["warning"]
    assert max(w["ctl_end_raw"] for w in plan["weeks"]) < 120


def test_hours_cap_warns():
    plan = _plan(hours_available=2)
    assert any("h/wk" in m for m in plan["warnings"])
    ctl = 41.0
    for w in plan["weeks"]:
        ctl = _ctl_step_week(ctl, w["training_tss"])
        assert abs(w["ctl_end_raw"] - ctl) <= 0.05
        ctl = w["ctl_end_raw"]
