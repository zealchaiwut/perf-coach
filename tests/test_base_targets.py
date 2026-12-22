"""#2291 V-1 base phase: suggestion, progression, easier-week rules, plan phase, spec/schema docs."""
import pathlib
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from backend.services import base_targets as bt
from backend.services.v3_load_plan import build_load_plan

ROOT = pathlib.Path(__file__).parent.parent


def _weeks(runs, z2, km=None, strength=2):
    return [{"runs": r, "z2_minutes": z, "km": (km or r * 8), "strength": strength} for r, z in zip(runs, z2)]


# AC: targets suggested from the user's own history (median)
def test_baseline_is_median_of_own_weeks():
    b = bt.baseline_from_history(_weeks([5, 5, 6, 4, 5, 5], [200, 220, 210, 180, 215, 205]))
    assert b["run_count"] == 5
    assert b["z2_minutes"] == 208  # median of the six (205, 210)... rounded
    assert b["source"] == "history"


def test_baseline_ignores_weeks_without_runs_and_uses_last_eight():
    wk = _weeks([0, 0] + [3] * 10, [0, 0] + [90] * 10)
    b = bt.baseline_from_history(wk)
    assert b["weeks_used"] == 8 and b["run_count"] == 3


def test_no_history_falls_back_to_defaults():
    b = bt.baseline_from_history([])
    assert b["source"] == "default" and b["run_count"] == bt.DEFAULTS["run_count"]


# AC: second user with different history -> different targets
def test_different_history_gives_different_targets():
    a = bt.baseline_from_history(_weeks([5] * 6, [210] * 6))
    c = bt.baseline_from_history(_weeks([3] * 6, [90] * 6))
    assert a["z2_minutes"] != c["z2_minutes"] and a["run_count"] != c["run_count"]
    sa = bt.progress_block(a, 4, easier_every=3)
    sc = bt.progress_block(c, 4, easier_every=3)
    assert [w["z2_minutes"] for w in sa] != [w["z2_minutes"] for w in sc]


# AC: progression at most ~10% a week
def test_progression_never_exceeds_ten_percent():
    base = bt.baseline_from_history(_weeks([5] * 6, [200] * 6))
    series = bt.progress_block(base, 8, easier_every=0)
    z2 = [w["z2_minutes"] for w in series]
    assert z2[0] == 200
    for prev, cur in zip(z2, z2[1:]):
        assert cur <= prev * 1.10 + 1
        assert cur > prev


# AC: easier week every 3rd week, progression continues uncut
def test_every_third_week_is_easier_and_series_continues():
    base = bt.baseline_from_history(_weeks([5] * 6, [200] * 6))
    s = bt.progress_block(base, 6, easier_every=3, easier_pct=0.25)
    kinds = [w["kind"] for w in s]
    assert kinds == ["build", "build", "easier", "build", "build", "easier"]
    assert s[2]["z2_minutes"] < s[1]["z2_minutes"]
    assert s[3]["z2_minutes"] == round(200 * 1.1 ** 2)  # continues as if no deload


def test_easier_every_setting_changes_cadence():
    base = bt.baseline_from_history(_weeks([5] * 6, [200] * 6))
    s = bt.progress_block(base, 4, easier_every=2)
    assert [w["kind"] for w in s] == ["build", "easier", "build", "easier"]


# AC: first weeks after an A race are recovery at 50-60 %
def test_recovery_weeks_after_a_race_at_55_percent():
    base = bt.baseline_from_history(_weeks([5] * 6, [200] * 6))
    s = bt.progress_block(base, 5, recovery_weeks=2, easier_every=3)
    assert [w["kind"] for w in s[:2]] == ["recovery", "recovery"]
    assert all(0.5 <= w["z2_minutes"] / 200 <= 0.6 for w in s[:2])
    assert s[2]["z2_minutes"] == 200 and s[2]["kind"] == "build"


def test_intensity_target_is_92_6_2():
    base = bt.baseline_from_history([])
    assert bt.progress_block(base, 1)[0]["intensity"] == [92, 6, 2]


# AC: block suggestion after an A race
def _race(d, **kw):
    return SimpleNamespace(id=None, race_date=d, name="Osaka", season_start=kw.get("season_start"))


def test_suggestion_runs_eight_weeks_after_recovery():
    s = bt.suggest_block_after_race(_race(date(2027, 2, 28)), None, recovery_days=14)
    assert s["start_date"] == "2027-03-15"
    assert date.fromisoformat(s["end_date"]) == date(2027, 3, 15) + timedelta(weeks=8) - timedelta(days=1)


def test_suggestion_stops_at_next_season_build():
    nxt = _race(date(2027, 8, 29), season_start=date(2027, 4, 30))
    s = bt.suggest_block_after_race(_race(date(2027, 2, 28)), nxt, recovery_days=14)
    assert s["end_date"] == "2027-04-29"


# TSS derived from target minutes
def test_week_tss_scales_with_minutes():
    lo = bt.week_tss({"z2_minutes": 150, "strength_sessions": 2})
    hi = bt.week_tss({"z2_minutes": 300, "strength_sessions": 2})
    assert 0 < lo < hi
    assert bt.week_tss({"z2_minutes": 200, "strength_sessions": 2}) > bt.week_tss({"z2_minutes": 200, "strength_sessions": 0})


# AC: season chart labels base weeks "Base"
def test_load_plan_labels_block_weeks_base():
    start, race = date(2027, 3, 1), date(2027, 5, 9)
    block = [date(2027, 3, 15) + timedelta(weeks=i) for i in range(7)]
    bw = {ws: {"tss": 180.0, "targets": {"z2_minutes": 200}} for ws in block}
    plan = build_load_plan({"start": start, "end": race}, None, date(2027, 3, 1), ctl=40.0, base_weeks=bw)
    by = {w["week_start"]: w for w in plan["weeks"]}
    for ws in block:
        if ws in by and by[ws]["phase"] not in ("race_week", "taper"):
            assert by[ws]["phase"] == "base" and by[ws]["phase_label"] == "Base"
            assert by[ws]["training_tss"] == 180.0
    assert by[date(2027, 3, 1)]["phase"] != "base"
    assert plan["weeks"][-1]["phase"] == "race_week"


def test_no_base_weeks_leaves_plan_unchanged():
    a = build_load_plan({"start": date(2027, 3, 1), "end": date(2027, 5, 9)}, None, date(2027, 3, 1), ctl=40.0)
    assert all(w["phase"] != "base" for w in a["weeks"])


def test_recovery_day_window_beats_base():
    ranges = [{"start": "2027-03-15", "end": "2027-03-21", "label": "Travel"}]
    bw = {date(2027, 3, 15): {"tss": 180.0, "targets": {}}}
    plan = build_load_plan({"start": date(2027, 3, 1), "end": date(2027, 5, 9)}, {"blocked_ranges": ranges}, date(2027, 3, 1), ctl=40.0, base_weeks=bw)
    wk = next(w for w in plan["weeks"] if w["week_start"] == date(2027, 3, 15))
    assert wk["phase"] == "blocked"


# Docs
def test_spec_and_schema_documented():
    assert (ROOT / "docs/revamp/specs/roadmap-v-w.md").exists()
    assert "## base_blocks" in (ROOT / "SCHEMA.md").read_text()
