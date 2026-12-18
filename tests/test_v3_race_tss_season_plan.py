"""V3-1 / V3-2 / V3-3 acceptance: race TSS, season cut, load plan."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.services.race_tss_estimate import estimate_race_tss, default_planned_rpe
from backend.services.season import cut_seasons
from backend.services.v3_load_plan import build_load_plan, merge_v3_settings

REPO = Path(__file__).resolve().parents[1]
COMMON = (REPO / "frontend/js/lib/app-common.js").read_text()
CSS = (REPO / "frontend/css/revamp.css").read_text()


def _race(**kw):
    base = dict(
        status="planned",
        planned_rpe=None,
        user_id=None,
        goal_time_seconds=None,
        actual_time_seconds=None,
        tss_if_override=None,
        race_type="race",
        role="pb",
        priority="A",
        distance_km=21.1,
        name="Race",
        race_date=date(2026, 12, 13),
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_adda_half_c_rpe6_about_121():
    race = _race(
        name="Adda Half",
        priority="C",
        planned_rpe=6,
        distance_km=21.1,
        goal_time_seconds=2 * 3600 + 6 * 60,
    )
    out = estimate_race_tss(race, None)
    assert out["tss"] is not None
    assert abs(out["tss"] - 121) <= 3


def test_bangsaen21_b_rpe9_about_160():
    race = _race(
        name="Bangsaen21",
        priority="B",
        planned_rpe=9,
        distance_km=21.1,
        goal_time_seconds=1 * 3600 + 50 * 60,
    )
    est = 1 * 3600 + 58 * 60 + 20
    out = estimate_race_tss(race, est)
    assert out["tss"] is not None
    assert abs(out["tss"] - 160) <= 4


def test_osaka_a_rpe8_about_286():
    race = _race(
        name="Osaka Marathon",
        priority="A",
        planned_rpe=8,
        distance_km=42.2,
        goal_time_seconds=4 * 3600 + 30 * 60,
    )
    est = 4 * 3600 + 27 * 60 + 54
    out = estimate_race_tss(race, est)
    assert out["tss"] is not None
    assert abs(out["tss"] - 286) <= 4


def test_done_race_returns_logged_tss():
    race = _race(status="done", name="Bangsaen42", distance_km=42.2, priority="A")
    session = MagicMock()
    w = SimpleNamespace(workout_type="Race", name="Bangsaen42", workout_date=race.race_date, tss=296)
    session.query.return_value.filter.return_value.all.return_value = [w]
    from unittest.mock import patch

    with patch("backend.services.race_day_tss.session_tss", return_value={"tss": 296}):
        out = estimate_race_tss(race, None, session=session)
    assert out["tss"] == 296
    assert out["source"] == "logged"


def test_c_payload_has_no_status_estimate():
    from backend.services.race_tss_estimate import v3_race_payload_fields

    race = _race(priority="C", planned_rpe=6, goal_time_seconds=7560)
    fields = v3_race_payload_fields(race, status_estimate_sec=8000)
    assert fields["status_estimate_sec"] is None
    assert fields["priority"] == "C"


def test_default_planned_rpe():
    assert default_planned_rpe(_race(priority="C", distance_km=21.1)) == 6
    assert default_planned_rpe(_race(priority="A", distance_km=42.2)) == 8
    assert default_planned_rpe(_race(priority="A", distance_km=21.1)) == 9
    assert default_planned_rpe(_race(priority="B", distance_km=21.1)) == 9


def test_js_c_long_run_badge_is_letter_c():
    assert "function raceBadgeKind" in COMMON
    body = COMMON.split("function raceBadgeKind")[1].split("function ")[0]
    assert "role === \"long_run\"" not in body
    assert 'r.race_type === "checkpoint"' in body
    assert "r.priority" in body


def test_badge_colors_navy_amber_teal():
    assert ".rv-race-pr--a" in CSS
    assert ".rv-race-pr--b" in CSS
    assert ".rv-race-pr--c" in CSS


def test_season_cut_bangsaen42_osaka():
    a1 = _race(name="Bangsaen42", race_date=date(2026, 11, 15), priority="A")
    a2 = _race(name="Osaka Marathon", race_date=date(2027, 2, 28), priority="A")
    seasons = cut_seasons(
        [a1, a2],
        recovery_days=14,
        first_activity=date(2026, 5, 1),
        today=date(2026, 11, 29),
    )
    assert len(seasons) == 2
    assert seasons[0]["name"] == "Bangsaen42 season"
    assert seasons[0]["start"] == date(2026, 5, 15)
    assert seasons[0]["end"] == date(2026, 11, 15)
    assert seasons[0]["recovery_start"] == date(2026, 11, 16)
    assert seasons[0]["recovery_end"] == date(2026, 11, 29)
    assert seasons[1]["name"] == "Osaka Marathon season"
    assert seasons[1]["start"] == date(2026, 11, 30)
    assert seasons[1]["end"] == date(2027, 2, 28)

    inside = [
        _race(name="Adda Half", race_date=date(2026, 12, 13), priority="C"),
        _race(name="Bangsaen21", race_date=date(2026, 12, 20), priority="B"),
        _race(name="RAM Hero Run", race_date=date(2027, 1, 10), priority="C"),
        _race(name="Pocari Half", race_date=date(2027, 1, 17), priority="C"),
        _race(name="Khun Dan Half", race_date=date(2027, 1, 31), priority="C"),
    ]
    osaka = seasons[1]
    for r in inside:
        assert osaka["start"] <= r.race_date <= osaka["end"], r.name


def test_first_season_ignores_an_old_first_workout():
    a = _race(name="Bangsaen42", race_date=date(2026, 11, 15))
    seasons = cut_seasons([a], first_activity=date(2024, 1, 8))
    assert seasons[0]["start"] == date(2026, 5, 15)


def test_manual_season_start_overrides_the_previous_a_race():
    a1 = _race(name="Bangsaen42", race_date=date(2026, 11, 15))
    a2 = _race(name="Osaka Marathon", race_date=date(2027, 2, 28), season_start=date(2026, 12, 20))
    seasons = cut_seasons([a1, a2], recovery_days=14, first_activity=date(2024, 1, 1))
    assert seasons[1]["start"] == date(2026, 12, 20)


def test_season_extra_a_in_august_is_three():
    races = [
        _race(name="August A", race_date=date(2026, 8, 15), priority="A"),
        _race(name="Bangsaen42", race_date=date(2026, 11, 15), priority="A"),
        _race(name="Osaka Marathon", race_date=date(2027, 2, 28), priority="A"),
    ]
    seasons = cut_seasons(races, recovery_days=14, first_activity=date(2026, 1, 1))
    assert len(seasons) == 3


def test_season_zero_a_races_one_open():
    seasons = cut_seasons([], recovery_days=14, first_activity=date(2026, 3, 1))
    assert len(seasons) == 1
    assert seasons[0]["open"] is True
    assert seasons[0]["start"] == date(2026, 3, 1)


def _fixture_races():
    return [
        _race(name="Adda Half", priority="C", planned_rpe=6, distance_km=21.1,
              race_date=date(2026, 12, 13), goal_time_seconds=2 * 3600 + 6 * 60),
        _race(name="Bangsaen21", priority="B", planned_rpe=9, distance_km=21.1,
              race_date=date(2026, 12, 20), goal_time_seconds=1 * 3600 + 50 * 60,
              status_estimate_sec=1 * 3600 + 58 * 60 + 20),
        _race(name="RAM Hero Run", priority="C", planned_rpe=5, distance_km=21.1,
              race_date=date(2027, 1, 10), goal_time_seconds=2 * 3600 + 10 * 60),
        _race(name="Pocari Half", priority="C", planned_rpe=6, distance_km=21.1,
              race_date=date(2027, 1, 17), goal_time_seconds=2 * 3600 + 5 * 60),
        _race(name="Khun Dan Half", priority="C", planned_rpe=7, distance_km=21.1,
              race_date=date(2027, 1, 31), goal_time_seconds=2 * 3600 + 6 * 60),
        _race(name="Osaka Marathon", priority="A", planned_rpe=8, distance_km=42.2,
              race_date=date(2027, 2, 28), goal_time_seconds=4 * 3600 + 30 * 60,
              status_estimate_sec=4 * 3600 + 27 * 60 + 54),
    ]


def test_load_plan_fixture_phases_and_identity():
    season = {
        "name": "Osaka Marathon season",
        "start": date(2026, 11, 30),
        "end": date(2027, 2, 28),
    }
    settings = merge_v3_settings({
        "blocked_ranges": [{"start": "2026-12-27", "end": "2027-01-01"}],
    })
    plan = build_load_plan(
        season, settings, date(2026, 11, 29), ctl=41.0, races=_fixture_races()
    )
    weeks = {w["week_start"]: w for w in plan["weeks"]}
    b21 = weeks[date(2026, 12, 14)]
    assert b21["phase"] == "mini_taper"
    w21 = weeks[date(2026, 12, 21)]
    w28 = weeks[date(2026, 12, 28)]
    assert w21["phase"] in ("recovery", "blocked")
    assert w28["phase"] in ("recovery", "blocked")
    taper = [w for w in plan["weeks"] if w["phase"] in ("taper", "race_week")]
    assert len(taper) == 3
    peaks = [w["training_tss"] for w in plan["weeks"] if w["phase"] == "peak"]
    if peaks:
        assert 380 <= max(peaks) <= 500
    else:
        assert plan["peak_week_tss"] >= 350
    assert abs(plan["race_day_tsb"] - 18) <= 12 or plan["weeks"][-1]["phase"] == "race_week"
    for w in plan["weeks"]:
        assert abs(w["target_tss"] - w["training_tss"]) < 0.15
    ctl = 41.0
    prev = None
    for w in plan["weeks"]:
        jump = w["ctl_end"] - ctl
        after_cut = prev in ("easier", "recovery", "blocked", "mini_taper")
        if w["phase"] in ("build", "easier") and not after_cut:
            assert jump <= 4.05, (w["week_start"], jump, w["phase"])
        ctl = w["ctl_end"]
        prev = w["phase"]


def test_ensure_blocks_round_trip():
    from backend.services.session_exercises import ensure_blocks

    old = {"exercises": [{"name": "Press", "sets": [{"kg": 40, "reps": 8}]}]}
    out = ensure_blocks(old)
    assert out["sections"][0]["type"] == "straight"
    assert out["sections"][0]["exercises"][0]["name"] == "Press"
    again = ensure_blocks(out)
    assert again["sections"][0]["params"] == out["sections"][0]["params"]
    rich = {
        "sections": [
            {
                "type": "emom",
                "params": {"minutes": 8, "minute_rule": "odd"},
                "exercises": [{"name": "KB swing"}],
            }
        ]
    }
    kept = ensure_blocks(rich)
    assert kept["sections"][0]["params"]["minutes"] == 8
    assert kept["sections"][0]["type"] == "emom"
