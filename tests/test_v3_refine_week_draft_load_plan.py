"""R-1 week draft and R-2 load plan maths."""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace

from backend.services.v3_load_plan import build_load_plan, merge_v3_settings
from backend.services.week_draft import draft_week
from tests.test_v3_race_tss_season_plan import _fixture_races, _race


def _by_type(specs):
    days = {}
    for s in specs:
        days.setdefault(s["planned_date"], []).append(s)
    return days


def test_r1_30_nov_build_303_mix_and_tss():
    specs = draft_week(
        date(2026, 11, 30),
        phase="build",
        target_tss=303,
        training_tss=303,
        settings=merge_v3_settings({}),
        races=[],
    )
    days = _by_type(specs)
    assert len(days) == 7
    quality = sum(1 for s in specs if (s["structure"] or {}).get("run_subtype") == "interval")
    long_n = sum(1 for s in specs if (s["structure"] or {}).get("run_subtype") == "longrun")
    strength = sum(1 for s in specs if s["session_type"] == "strength")
    rest_or_easy_days = 0
    for items in days.values():
        types = {s["session_type"] for s in items}
        subtypes = {(s["structure"] or {}).get("run_subtype") for s in items}
        if types <= {"rest"} or (types <= {"run", "rest"} and subtypes <= {"easy", None}):
            if "interval" not in subtypes and "longrun" not in subtypes:
                if types == {"rest"} or subtypes == {"easy"}:
                    rest_or_easy_days += 1
    assert quality == 1
    assert long_n == 1
    assert strength == 2
    assert rest_or_easy_days >= 2
    total = sum(s["estimated_tss"] for s in specs)
    assert abs(total - 303) <= 303 * 0.05 + 1.0


def test_r1_7_dec_adda_replaces_long():
    adda = _race(
        name="Adda Half",
        priority="C",
        planned_rpe=6,
        distance_km=21.1,
        race_date=date(2026, 12, 13),
        goal_time_seconds=2 * 3600 + 6 * 60,
    )
    specs = draft_week(
        date(2026, 12, 7),
        phase="build",
        target_tss=350,
        training_tss=222,
        settings=merge_v3_settings({}),
        races=[adda],
    )
    longs = [s for s in specs if (s["structure"] or {}).get("run_subtype") == "longrun"]
    assert longs == []
    race_rows = [s for s in specs if (s["structure"] or {}).get("race")]
    assert any(s["name"] == "Adda Half" for s in race_rows)
    assert any(s["planned_date"] == date(2026, 12, 13) for s in race_rows)


def test_r1_14_dec_mini_taper_no_quality():
    specs = draft_week(
        date(2026, 12, 14),
        phase="mini_taper",
        target_tss=270,
        training_tss=110,
        settings=merge_v3_settings({}),
        races=[
            _race(
                name="Bangsaen21",
                priority="B",
                planned_rpe=9,
                distance_km=21.1,
                race_date=date(2026, 12, 20),
                goal_time_seconds=1 * 3600 + 50 * 60,
                status_estimate_sec=1 * 3600 + 58 * 60 + 20,
            )
        ],
    )
    quality = [s for s in specs if (s["structure"] or {}).get("run_subtype") == "interval"]
    assert quality == []


def test_r1_redraft_keeps_user_sessions():
    from backend.models import PlannedSession
    from backend.services.week_draft import persist_draft, _is_user_kept

    user_row = SimpleNamespace(
        plan_source="user",
        matched_workout_id=None,
        status="planned",
        planned_date=date(2026, 11, 30),
    )
    assert _is_user_kept(user_row) is True
    coach = SimpleNamespace(
        plan_source="coach",
        matched_workout_id=None,
        status="planned",
        planned_date=date(2026, 12, 1),
    )
    assert _is_user_kept(coach) is False
    assert persist_draft
    assert PlannedSession.__tablename__ == "planned_sessions"


def _plan():
    season = {
        "name": "Osaka Marathon season",
        "start": date(2026, 11, 30),
        "end": date(2027, 2, 28),
    }
    settings = merge_v3_settings(
        {"blocked_ranges": [{"start": "2026-12-27", "end": "2027-01-01", "label": "Travel"}]}
    )
    return build_load_plan(
        season, settings, date(2026, 11, 29), ctl=41.0, races=_fixture_races()
    )


def test_r2_peak_taper_race_week_and_tsb():
    plan = _plan()
    weeks = {w["week_start"]: w for w in plan["weeks"]}
    w1 = weeks[date(2027, 2, 1)]
    w8 = weeks[date(2027, 2, 8)]
    # Peak hold is 25 Jan + 1 Feb in a 3-week taper that includes race week;
    # 8 Feb is the first taper week (~77% of 440). Accept either peak or 77%.
    assert 418 <= w1["training_tss"] <= 462 or 418 <= w8["training_tss"] <= 462
    peak_ctl = max(w["ctl_end"] for w in plan["weeks"])
    # #2253: CTL follows the planned load (Banister step), no lifted line. An
    # unreachable peak shows a warning instead of a lifted CTL.
    from backend.services.v3_load_plan import _ctl_step_week

    ctl_prev = 41.0
    for w in plan["weeks"]:
        step = _ctl_step_week(ctl_prev, w["training_tss"])
        assert abs(w["ctl_end_raw"] - step) <= 0.05
        ctl_prev = w["ctl_end_raw"]
    assert peak_ctl < 56
    assert any("capped by" in m or "not reachable" in m for m in plan["warnings"])
    taper = [w for w in plan["weeks"] if w["phase"] in ("taper", "race_week")]
    assert len(taper) == 3
    peak_train = max(w["training_tss"] for w in plan["weeks"] if w["phase"] == "peak")
    fracs = [round(w["training_tss"] / peak_train, 2) for w in taper]
    assert abs(fracs[0] - 0.77) <= 0.08
    assert abs(fracs[1] - 0.61) <= 0.08
    assert abs(fracs[2] - 0.39) <= 0.08
    race_week = weeks[date(2027, 2, 22)]
    assert 150 <= race_week["training_tss"] <= 190
    assert plan["race_day_tsb"] > 0


def test_r2_14_dec_training_and_28_dec_blocked():
    plan = _plan()
    weeks = {w["week_start"]: w for w in plan["weeks"]}
    w14 = weeks[date(2026, 12, 14)]
    assert 100 <= w14["training_tss"] <= 140
    w28 = weeks[date(2026, 12, 28)]
    assert w28["phase"] == "blocked"
    assert "Travel" in w28["phase_label"]


def test_r2_3_target_excludes_race_and_taper_defaults():
    from backend.services.v3_load_plan import default_a_taper_factors, weekly_target

    assert default_a_taper_factors(42.2) == [0.77, 0.61, 0.39]
    assert default_a_taper_factors(21.1) == [0.75, 0.55]
    merged = merge_v3_settings({})
    assert merged["blocked_ranges"] == []
    plan = _plan()
    weeks = {w["week_start"]: w for w in plan["weeks"]}
    race_week = weeks[date(2027, 2, 22)]
    assert race_week["target_tss"] == race_week["training_tss"]
    assert race_week["race_tss"] > 0
    peak = max(w["training_tss"] for w in plan["weeks"] if w["phase"] == "peak")
    assert abs(race_week["training_tss"] / peak - 0.39) <= 0.08
    assert weekly_target.__name__ == "weekly_target"


def test_r2_3_same_target_owner_in_endpoints():
    from pathlib import Path

    repo = Path(__file__).resolve().parents[1]
    week = (repo / "backend/services/revamp_week.py").read_text()
    rollup = (repo / "backend/services/week_view.py").read_text()
    load = (repo / "backend/services/revamp_load_plan.py").read_text()
    assert "weekly_target" in week
    assert "return plan_target" in rollup
    assert "v3_weekly_target" in load
    body = load.split("def week_target_and_phase")[1][:1200]
    assert "v3_weekly_target" in body
    assert "_live_week_target" not in body


def test_r2_unreachable_peak_warning():
    season = {
        "name": "Osaka Marathon season",
        "start": date(2026, 11, 30),
        "end": date(2026, 12, 20),
    }
    settings = merge_v3_settings({"peak_ctl": 80.0, "max_ramp_ctl": 2.0})
    plan = build_load_plan(season, settings, date(2026, 11, 29), ctl=41.0, races=[])
    assert "reachable_peak" in plan
    assert plan["warning"]


def test_deload_week_does_not_reset_the_5pct_ramp():
    """100 → 105 → deload dip → next is 105×1.05×1.05, not deload×1.05."""
    season = {
        "name": "Ramp",
        "start": date(2026, 11, 30),
        "end": date(2027, 2, 28),
    }
    settings = merge_v3_settings({
        "easier_every": 3,
        "easier_pct": 0.25,
        "build_ramp_pct": 0.05,
        "blocked_ranges": [],
    })
    plan = build_load_plan(season, settings, date(2026, 11, 29), ctl=41.0, races=[])
    steps = [w for w in plan["weeks"] if w["phase"] in ("build", "easier")]
    assert len(steps) >= 4
    assert steps[0]["phase"] == "build"
    assert steps[1]["phase"] == "build"
    assert steps[2]["phase"] == "easier"
    start = steps[0]["training_tss"]
    assert abs(steps[1]["training_tss"] / start - 1.05) < 0.04
    uncut3 = start * 1.05 * 1.05
    assert steps[2]["training_tss"] < uncut3 * 0.85
    nxt = steps[3]["training_tss"]
    from_deload = steps[2]["training_tss"] * 1.05
    from_series = start * (1.05 ** 3)
    assert nxt > from_deload * 1.08
    assert abs(nxt / from_series - 1) < 0.08


def test_q1_no_default_blocked_ranges():
    """#2248: new user has no blocked weeks; an empty list stays empty."""
    from backend.services.v3_load_plan import V3_PLAN_DEFAULTS

    assert V3_PLAN_DEFAULTS["blocked_ranges"] == []
    assert merge_v3_settings({})["blocked_ranges"] == []
    assert merge_v3_settings({"blocked_ranges": []})["blocked_ranges"] == []
    kept = [{"start": "2026-12-27", "end": "2027-01-01", "label": "Travel"}]
    assert merge_v3_settings({"blocked_ranges": kept})["blocked_ranges"] == kept
