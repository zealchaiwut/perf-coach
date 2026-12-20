"""#2250: recovery / mini-taper / blocked windows apply per day (load plan)."""
from datetime import date

from backend.services.v3_load_plan import (
    build_load_plan, merge_v3_settings, phase_label_from_days, recovery_days_after,
)
from tests.test_v3_race_tss_season_plan import _fixture_races

SEASON = {"name": "S", "start": date(2026, 11, 30), "end": date(2027, 2, 28)}


def _weeks(blocked=True):
    s = merge_v3_settings({"blocked_ranges": [{"start": "2026-12-27", "end": "2027-01-01", "label": "Travel"}] if blocked else []})
    plan = build_load_plan(SEASON, s, date(2026, 11, 29), ctl=41.0, races=_fixture_races())
    return {w["week_start"]: w for w in plan["weeks"]}


def test_every_week_has_seven_days():
    for w in _weeks().values():
        assert len(w["days"]) == 7
        assert all({"date", "phase"} <= set(d) for d in w["days"])


def test_mixed_week_21_dec_per_day_phases_and_label():
    w = _weeks()[date(2026, 12, 21)]
    assert [d["phase"] for d in w["days"]] == ["recovery"] * 4 + ["build"] * 2 + ["blocked"]
    assert w["phase_label"] == "Recovery Mon–Thu · Build Fri–Sat · Travel Sun"
    assert w["phase"] == "recovery"  # underlying week phase kept for the chart


def test_mixed_week_tss_is_prorated_not_flat():
    w = _weeks()[date(2026, 12, 21)]
    uniform_build = _weeks()[date(2026, 12, 7)]["training_tss"]
    # 1 blocked + 4 recovery days: less than a fully open build week, more than zero.
    assert 0 < w["training_tss"] < _weeks()[date(2026, 11, 30)]["training_tss"]
    assert uniform_build > 0


def test_uniform_week_label_unchanged():
    w = _weeks()[date(2026, 12, 7)]
    assert w["phase_label"] == "Build"
    assert {d["phase"] for d in w["days"]} == {"build"}


def test_recovery_length_helper():
    cfg = merge_v3_settings({})
    assert recovery_days_after(cfg, "B") == 4
    assert recovery_days_after(cfg, "A") == 14


def test_label_merges_runs():
    days = [{"phase": "recovery"}] * 2 + [{"phase": "build"}] * 5
    assert phase_label_from_days(days, "x") == "Recovery Mon–Tue · Build Wed–Sun"
