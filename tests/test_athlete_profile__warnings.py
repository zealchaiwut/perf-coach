"""#2269 AC: consistency warnings (owner values) + pain keyword rules."""
from datetime import date

from backend.services.athlete_profile import pain_flags, threshold_warnings

TODAY = date(2026, 12, 21)


def _profile(**over):
    p = {
        "as_of": TODAY.isoformat(), "pace_vs_cp_pct": None,
        "thresholds": {
            "cp": {"value": 297, "source": "manual", "set_at": "2026-11-24T00:00:00+00:00"},
            "threshold_pace": {"value": 360, "source": None, "set_at": None},
            "threshold_hr": {"value": 150, "source": "manual", "set_at": "2026-11-23T00:00:00+00:00"},
            "max_hr": {"value": 180, "source": None, "set_at": None},
            "zone2_hr": {"min": 130, "max": 149, "source": None, "set_at": None},
        },
    }
    p.update(over)
    return p


def _codes(p):
    return {w["code"] for w in threshold_warnings(p)}


def test_owner_values_show_the_three_warnings():
    assert _codes(_profile()) == {"zone2_near_threshold", "threshold_hr_vs_max", "threshold_pace_no_date"}


def test_clean_profile_has_no_warnings():
    p = _profile()
    p["thresholds"]["zone2_hr"]["max"] = 130
    p["thresholds"]["threshold_hr"]["value"] = 160
    p["thresholds"]["threshold_pace"]["set_at"] = "2026-12-01T00:00:00+00:00"
    assert _codes(p) == set()


def test_pace_vs_cp_over_5_percent():
    p = _profile(pace_vs_cp_pct=-6.2)
    assert "pace_cp_disagree" in _codes(p)
    assert "pace_cp_disagree" not in _codes(_profile(pace_vs_cp_pct=4.0))


def test_stale_value_over_six_weeks():
    p = _profile()
    p["thresholds"]["cp"]["set_at"] = "2026-10-01T00:00:00+00:00"
    assert "cp_stale" in _codes(p)


def test_pain_flags_light_and_real():
    f = {x["area"]: x for x in pain_flags([("review", "calf felt tight"), ("check-in", "sharp pain in my shin")])}
    assert f["calf"]["severity"] == "light"
    assert f["shin"]["severity"] == "real"
    assert pain_flags([("review", "felt great")]) == []
