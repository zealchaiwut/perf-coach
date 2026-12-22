"""#2323: the long-run length rule, one function: max(floor, min(growth cap, share cap))."""
from backend.services.week_draft import long_run_minutes, draft_week
from datetime import date


def test_floor_wins_over_share_in_small_recovery_week():
    m, why = long_run_minutes(floor=45, recent_longest=100, week_km=12, pace=None, reduced=True)
    assert m == 45 and "floor" in why and "12 km" in why


def test_share_wins_over_growth():
    m, why = long_run_minutes(floor=60, recent_longest=100, week_km=30, pace=None, reduced=False)
    assert 60 < m < 110 and "week's km" in why


def test_growth_wins_in_normal_build_week():
    m, why = long_run_minutes(floor=60, recent_longest=90, week_km=90, pace=None, reduced=False)
    assert m == 99 and "recent longest" in why


def test_reduced_week_ignores_recent_longest():
    m, _ = long_run_minutes(floor=45, recent_longest=150, week_km=25, pace=None, reduced=True)
    assert m < 100


def test_share_setting_overrides_default():
    a, _ = long_run_minutes(floor=30, recent_longest=200, week_km=50, pace=None, reduced=False, share=0.30)
    b, _ = long_run_minutes(floor=30, recent_longest=200, week_km=50, pace=None, reduced=False, share=0.40)
    assert a < b


def test_hard_cap():
    m, _ = long_run_minutes(floor=60, recent_longest=None, week_km=None, pace=None, reduced=False, budget_min=400)
    assert m == 150


def test_reduced_week_22km_lands_60_to_75():
    m, _ = long_run_minutes(floor=45, recent_longest=150, week_km=22, pace=None, reduced=True)
    assert 60 <= m <= 75


def test_recovery_week_draft_long_run_follows_week():
    specs = draft_week(date(2026, 12, 21), phase="recovery", target_tss=120, planned_km=22)
    lr = [s for s in specs if s.get("run_subtype") == "longrun" or (s.get("structure") or {}).get("run_subtype") == "longrun"]
    for s in lr:
        assert (s["structure"].get("duration_minutes") or 0) <= 75
