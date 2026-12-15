"""#2198: your_days today group carries checkin_summary (logged, weight, feet) from daily_basics, not the inline form fields."""
from backend.services.revamp_home import _v4_checkin_summary


def test_not_logged_when_nothing_saved():
    s = _v4_checkin_summary({"weight_kg": None, "feet": None, "lunch_rule": None, "fields": {"x": 1}})
    assert s == {"logged": False, "weight_kg": None, "feet": None}


def test_logged_with_weight_and_feet():
    s = _v4_checkin_summary({"weight_kg": 89.5, "feet": 0, "lunch_rule": True})
    assert s == {"logged": True, "weight_kg": 89.5, "feet": 0}


def test_missing_daily_basics():
    assert _v4_checkin_summary(None) == {"logged": False, "weight_kg": None, "feet": None}


def test_summary_has_no_inline_form_fields():
    s = _v4_checkin_summary({"weight_kg": 90, "lunch_rule": True, "fields": {}})
    assert set(s) == {"logged", "weight_kg", "feet"}
