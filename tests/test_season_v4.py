"""Sprint 158 Season V4: overview API, tab layout, calibrate popover."""
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from backend.services.race_tss_estimate import estimate_race_tss
from backend.services.season_overview import _clock, _goal_check, _riegel, _run_as
from backend.services.v3_load_plan import build_load_plan, merge_v3_settings, weekly_target
from tests.test_v3_race_tss_season_plan import _fixture_races, _race

REPO = Path(__file__).resolve().parents[1]
SEASON_JS = (REPO / "frontend/js/v3-season.js").read_text()
PERF_HTML = (REPO / "frontend/pages/v2-performance.html").read_text()
PLAN_JS = (REPO / "frontend/js/v2-training-plan.js").read_text()
OVERVIEW_PY = (REPO / "backend/services/season_overview.py").read_text()
ROUTER = (REPO / "backend/routers/v3_season.py").read_text()
MOCK = (REPO / "docs/revamp/mocks/v3/Season.dc.html").read_text()
MOCK_CAL = (REPO / "docs/revamp/mocks/v3/Season-calibrate.dc.html").read_text()


def test_overview_route_is_registered():
    assert '@router.get("/api/v2/season/overview")' in ROUTER
    assert '@router.patch("/api/v2/season/ui")' in ROUTER
    assert "build_overview" in ROUTER
    assert "/api/v2/season/overview" in SEASON_JS
    assert "/api/v2/season/ui" in SEASON_JS


def test_tab_has_no_helper_and_no_numbered_sections():
    assert "Season plans across weeks" not in PERF_HTML
    assert "1 · Races" not in SEASON_JS
    assert "4 · Projections" not in SEASON_JS
    assert "v3-proj-slot" not in SEASON_JS
    assert "Season &amp; load plan" in SEASON_JS
    assert 'aria-label="Load plan settings"' in SEASON_JS


def test_calibrate_is_a_popover():
    assert "Calibrate the load plan" in SEASON_JS
    assert "v3-cal-pop" in SEASON_JS
    assert "v3-gear" in SEASON_JS
    assert "All plan settings" in SEASON_JS
    assert "Season-calibrate.dc.html" in MOCK_CAL or "Calibrate the load plan" in MOCK_CAL


def test_race_list_toggle_and_even_tss_chips():
    assert "C-race targets" in SEASON_JS
    assert "show_c_race_targets" in SEASON_JS
    assert "show_completed_races" not in SEASON_JS  # toggle removed in #2069
    assert "Past races" not in SEASON_JS  # toggle removed in #2069; fold kept
    assert "Earlier · " not in SEASON_JS  # #2336: tabs replace the fold
    assert "data-race-tab" in SEASON_JS
    assert 'v3-hd">Time<' in SEASON_JS
    assert 'v3-hd">RPE<' not in SEASON_JS
    assert "v3-rl-tss" in SEASON_JS
    assert "v3-ts--real" in SEASON_JS
    assert "data-select-race" in SEASON_JS
    assert "syncRaceCardHeight" in SEASON_JS
    css = (REPO / "frontend/css/v3.css").read_text()
    assert "minmax(0, 5fr) minmax(0, 7fr)" in css  # #2089: 5/12 + 7/12
    assert "minmax(0,1fr) 76px 76px 52px 36px" in css
    assert "weekCtl" not in SEASON_JS
    assert "Gap to goal" in SEASON_JS
    assert "nowShare" not in SEASON_JS
    assert "v3-last-race" not in SEASON_JS
    assert "viewBox=\"0 0 800 540\"" not in SEASON_JS
    assert "SeasonGapChart" in SEASON_JS
    assert "xForDate" in (REPO / "frontend/js/v3-gap-chart.js").read_text()
    assert "backfill_race_prediction_history" in OVERVIEW_PY
    assert "timedelta(days=14)" not in OVERVIEW_PY
    assert "estimate_move" in SEASON_JS
    assert "Moved " in SEASON_JS


def test_load_plan_labels_and_timeline():
    assert "fitSeasonName" in SEASON_JS
    assert 'fill="#0b1530">' in SEASON_JS
    assert 'fill="#4d5600"' not in SEASON_JS
    assert 'y="200" text-anchor="middle"' not in SEASON_JS
    assert "CTL ' + Math.round(lastCtl)" not in SEASON_JS
    assert "n + \" races: \"" in SEASON_JS or "races: " in SEASON_JS
    assert "a_race_name" in SEASON_JS


def test_goal_check_rule():
    assert "goal_checks" in SEASON_JS
    assert "Keep " in SEASON_JS
    assert '">Set ' in SEASON_JS  # board 24d: "Keep 4:30" / "Set 4:36"
    race = _race(
        name="Bangsaen21",
        priority="B",
        planned_rpe=9,
        distance_km=21.1,
        race_date=date(2026, 12, 20),
        goal_time_seconds=1 * 3600 + 50 * 60,
        status="planned",
    )
    gc = _goal_check(race, 1 * 3600 + 57 * 60 + 39, {}, [], date(2026, 11, 30))
    assert gc is not None
    assert gc["suggested_sec"] == 1 * 3600 + 58 * 60
    osaka = _race(
        name="Osaka Marathon",
        priority="A",
        distance_km=42.2,
        race_date=date(2027, 2, 28),
        goal_time_seconds=4 * 3600 + 30 * 60,
        status="planned",
    )
    assert _goal_check(osaka, 4 * 3600 + 27 * 60 + 54, {}, [], date(2026, 11, 30)) is None


def test_c_run_as_words():
    assert _run_as(_race(priority="C", planned_rpe=6)) == "long run"
    assert _run_as(_race(priority="C", planned_rpe=7)) == "MP finish"


def test_taper_blocked_and_mini_taper_still_hold():
    season = {
        "name": "Osaka Marathon season",
        "start": date(2026, 11, 30),
        "end": date(2027, 2, 28),
    }
    settings = merge_v3_settings({"blocked_ranges": [{"start": "2026-12-27", "end": "2027-01-01", "label": "Travel"}]})
    plan = build_load_plan(season, settings, date(2026, 11, 29), ctl=41.0, races=_fixture_races())
    weeks = {w["week_start"]: w for w in plan["weeks"]}
    assert weeks[date(2026, 12, 14)]["phase"] == "mini_taper"
    assert weeks[date(2026, 12, 28)]["phase"] in ("recovery", "blocked")
    taper = [w for w in plan["weeks"] if w["phase"] in ("taper", "race_week")]
    assert len(taper) == 3
    race_week = weeks[date(2027, 2, 22)]
    assert race_week["race_tss"] > 0
    assert abs(race_week["target_tss"] - race_week["training_tss"]) < 0.15


def test_race_tss_from_rpe():
    adda = _race(priority="C", planned_rpe=6, distance_km=21.1, goal_time_seconds=2 * 3600 + 6 * 60)
    assert abs(estimate_race_tss(adda, None)["tss"] - 121) <= 3


def test_weekly_target_reads_applied_row_only():
    session = SimpleNamespace()
    # No LoadPlanWeek row → None (never a 288/300 fallback).
    from unittest.mock import patch

    with patch("backend.services.v3_load_plan.week_from_applied", return_value=None):
        assert weekly_target(session, "u", date(2026, 12, 1)) is None
    with patch(
        "backend.services.v3_load_plan.week_from_applied",
        return_value={"week_start": "2026-11-30", "phase": "build", "training_tss": 296, "target_tss": 296, "race_tss": 0},
    ):
        out = weekly_target(session, "u", date(2026, 11, 30))
    assert out["target_tss"] == 296
    assert out["race_tss"] == 0


def test_week_query_opens_training_week():
    assert "get('week')" in PLAN_JS or 'get("week")' in PLAN_JS
    assert "/v2/training/plan?week=" in SEASON_JS


def test_clock_and_riegel_helpers():
    assert _clock(6600) == "1:50:00"
    eq = _riegel(2 * 3600, 21.1, 42.195)
    assert 4 * 3600 < eq < 5 * 3600


def test_mock_files_exist():
    assert "Season & load plan" in MOCK or "Season &amp; load plan" in MOCK
    assert "C-race targets" in MOCK
    assert "Calibrate the load plan" in MOCK_CAL


def test_no_raw_keys_in_v4_copy():
    for bad in ("c_race", "mini_taper", "long_run"):
        assert f'>{bad}<' not in SEASON_JS
    assert "Loading…" not in SEASON_JS
    assert "Could not load season" in SEASON_JS
