"""#2123 — infer run subtype from laps and HR while unreviewed."""
from types import SimpleNamespace as NS

from backend.services.run_type_inference import displayed_run_subtype, infer_run_subtype


def lap(km, secs, hr):
    return {"distance_km": km, "duration_seconds": secs, "avg_hr": hr}


def test_alternating_fast_slow_is_interval():
    laps = [lap(1, 360, 140), lap(1, 220, 172), lap(1, 380, 150), lap(1, 215, 175),
            lap(1, 380, 152), lap(1, 218, 176), lap(1, 370, 150)]
    assert infer_run_subtype(laps) == "interval"


def test_steady_low_hr_is_easy():
    laps = [lap(1, 360 + i, 140 + i) for i in range(6)]
    assert infer_run_subtype(laps) == "easy"


def test_steady_high_hr_unknown():
    assert infer_run_subtype([lap(1, 330, 165)] * 5) is None


def test_too_few_laps_unknown():
    assert infer_run_subtype([lap(1, 330, 140)] * 2) is None


def test_displayed_only_when_unreviewed():
    laps = [lap(1, 360, 140)] * 5
    base = dict(workout_type="run", run_subtype=None, splits=laps)
    assert displayed_run_subtype(NS(reviewed_at=None, **base)) == "easy"
    assert displayed_run_subtype(NS(reviewed_at="2026-12-01", **base)) is None
    assert displayed_run_subtype(NS(reviewed_at=None, **{**base, "run_subtype": "tempo"})) == "tempo"
