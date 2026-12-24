"""#2375 AC: workout average HR has its own lower limit (60); samples/resting keep 20."""
import pytest
from types import SimpleNamespace

from backend.services.workout_merge import AVG_HR_MIN, clean_avg_hr, clean_hr, compute_best_values


@pytest.mark.parametrize("raw,expected", [(37, None), (59, None), (60, 60), (150, 150), (None, None)])
def test_avg_hr_limit(raw, expected):
    assert clean_avg_hr(raw) == expected


def test_single_sample_limit_stays_wide():
    assert AVG_HR_MIN == 60
    assert clean_hr(37) == 37 and clean_hr(19) is None and clean_hr(251) is None


def test_low_average_not_used_by_hr_tss(monkeypatch):
    import backend.services.tss as t
    monkeypatch.setattr(t, "get_user_thresholds", lambda uid, db: (None, 170, None))
    low = SimpleNamespace(duration_seconds=3600, avg_power_w=None, avg_pace_seconds_per_km=None, avg_hr=37, distance_km=None)
    ok = SimpleNamespace(duration_seconds=3600, avg_power_w=None, avg_pace_seconds_per_km=None, avg_hr=150, distance_km=None)
    assert t.estimate_tss_for_workout(low)[1] != "hr"
    assert t.estimate_tss_for_workout(ok)[1] == "hr"
