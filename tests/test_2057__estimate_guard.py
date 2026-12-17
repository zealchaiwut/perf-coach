"""#2057 — marathon estimate guard (pure, no HTTP)."""
from datetime import date, timedelta

from backend.services.estimate_guard import apply_guard

TODAY = date(2026, 12, 6)
MARATHON = 42.195


def _call(est, results, longs=(), pri="A", km=42.195):
    return apply_guard(est, results, longs, TODAY, priority=pri, distance_km=km)


def test_osaka_style_estimate_is_capped_with_numbers():
    # last marathon 5:29:32 on 15 Nov; estimate 4:14:17
    last = 5 * 3600 + 29 * 60 + 32
    sec, info = _call(4 * 3600 + 14 * 60 + 17, [(date(2026, 11, 15), MARATHON, last)])
    assert sec == round(last * 0.9)
    assert info["applied"] and info["note"] == "Capped by recent results"
    assert info["uncapped_sec"] == 4 * 3600 + 14 * 60 + 17
    assert info["best_equiv_sec"] == last


def test_not_capped_when_estimate_slower_than_floor():
    last = 5 * 3600
    sec, info = _call(last, [(date(2026, 11, 15), MARATHON, last)])
    assert sec == last and info is None


def test_lifted_after_30km_run_since_result():
    last = 5 * 3600
    sec, info = _call(4 * 3600, [(date(2026, 11, 15), MARATHON, last)], [date(2026, 11, 29)])
    assert sec == 4 * 3600 and info is None


def test_30km_run_before_result_does_not_lift():
    last = 5 * 3600
    sec, info = _call(4 * 3600, [(date(2026, 11, 15), MARATHON, last)], [date(2026, 11, 1)])
    assert info is not None


def test_results_older_than_120_days_ignored():
    old = TODAY - timedelta(days=121)
    sec, info = _call(4 * 3600, [(old, MARATHON, 5 * 3600)])
    assert sec == 4 * 3600 and info is None


def test_only_a_marathons():
    r = [(date(2026, 11, 15), MARATHON, 5 * 3600)]
    assert _call(4 * 3600, r, pri="B")[1] is None
    assert _call(4 * 3600, r, km=21.1)[1] is None


def test_half_marathon_result_projected_to_marathon():
    sec, info = _call(3 * 3600, [(date(2026, 11, 15), 21.1, 6000)])
    assert info and info["best_equiv_sec"] == round(6000 * (MARATHON / 21.1) ** 1.06)


def test_no_results_no_cap():
    assert _call(4 * 3600, [])[1] is None
