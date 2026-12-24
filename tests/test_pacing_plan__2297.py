"""#2297 race pacing plan: suggestions differ per user, label, validation, bundle/phone offline path."""
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from backend.services import pacing_plan as pp

ROOT = Path(__file__).resolve().parent.parent


def profile(cp=None, tpace=None, lthr=None, mhr=None):
    return {"thresholds": {"cp": {"value": cp}, "threshold_pace": {"value": tpace},
                           "threshold_hr": {"value": lthr}, "max_hr": {"value": mhr}}}


def race(km, goal):
    return NS(distance_km=km, goal_time_seconds=goal)


# AC1: suggestions differ correctly for two users with different zones and goals.
def test_suggestions_differ_for_two_users():
    a = pp.suggest(profile(cp=300, tpace=270, lthr=170), race(42.195, 3 * 3600 + 20 * 60))
    b = pp.suggest(profile(cp=220, tpace=330, lthr=158), race(21.1, 2 * 3600))
    assert a["options"]["pace"]["cap_value"] != b["options"]["pace"]["cap_value"]
    assert a["options"]["hr"]["cap_value"] != b["options"]["hr"]["cap_value"]
    assert a["options"]["power"]["cap_value"] != b["options"]["power"]["cap_value"]


def test_pace_rule_is_goal_plus_buffer_and_names_rule():
    s = pp.suggest(profile(), race(21.1, 7200))
    goal = round(7200 / 21.1)
    o = s["options"]["pace"]
    assert o["cap_value"] == goal + pp.PACE_BUFFER_SEC and o["then_target"] == goal
    assert "Goal pace" in o["rule"] and s["cap_km"] == 5


def test_hr_lower_share_for_longer_race():
    p = profile(lthr=170)
    full = pp.suggest(p, race(42.195, 12000))["options"]["hr"]["cap_value"]
    ten = pp.suggest(p, race(10, 3000))["options"]["hr"]["cap_value"]
    assert full < ten
    assert "threshold HR 170" in pp.suggest(p, race(42.195, 12000))["options"]["hr"]["rule"]


def test_power_is_goal_power_minus_3pct():
    o = pp.suggest(profile(cp=300, tpace=270), race(10, 3000))["options"]["power"]
    assert o["cap_value"] == round(o["then_target"] * 0.97)


def test_no_data_gives_no_options():
    assert pp.suggest(profile(), race(None, None))["options"] == {}


def test_label_hr_and_pace_and_power():
    assert pp.label({"cap_km": 5, "cap_type": "hr", "cap_value": 155, "then_target": 380}) == "First 5 km: HR ≤ 155 · then 6:20/km"
    assert pp.label({"cap_km": 5, "cap_type": "pace", "cap_value": 385}) == "First 5 km: ≥ 6:25/km"
    assert pp.label({"cap_km": 3, "cap_type": "power", "cap_value": 240, "then_target": 250}) == "First 3 km: ≤ 240 W · then 250 W"
    assert pp.label(None) is None


def test_validate():
    assert pp.validate(None) is None
    ok = pp.validate({"cap_type": "hr", "cap_value": 155})
    assert ok["cap_km"] == 5.0 and ok["cap_value"] == 155
    for bad in ({"cap_type": "x", "cap_value": 1}, {"cap_type": "hr"}, {"cap_type": "hr", "cap_value": -3},
                {"cap_type": "hr", "cap_value": 1, "cap_km": 0}):
        with pytest.raises(ValueError):
            pp.validate(bad)


# AC2: the phone race-morning screen shows the plan offline, from the bundle.
def test_bundle_carries_plan_and_phone_reads_cached_bundle():
    mb = (ROOT / "backend/services/mobile_bundle.py").read_text()
    assert '"pacing_plan_label": pacing_plan.label(race.pacing_plan)' in mb
    js = (ROOT / "frontend/js/m/home.js").read_text()
    assert "MStore.getBundle()" in js and "pacing_plan_label" in js and "fetch(" not in js
    assert "/js/m/home.js" in (ROOT / "frontend/sw.js").read_text()
    assert "/js/m/home.js" in (ROOT / "frontend/pages/m-shell.html").read_text()


def test_model_and_migration():
    assert "pacing_plan" in (ROOT / "backend/models.py").read_text()
    assert any("pacing_plan" in p.read_text() for p in (ROOT / "alembic/versions").glob("*pacing_plan*.py"))
