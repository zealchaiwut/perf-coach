"""#2274 (S-6): plan settings data for drafting v2."""
import pytest
from backend.services.v3_load_plan import (
    V3_PLAN_DEFAULTS, drafting_effect, merge_v3_settings, settings_from_row, validate_drafting_settings,
)


def test_defaults():
    d = merge_v3_settings(None)
    assert d["day_roles"] == ["strength_a", "quality+strength_b", "run", "quality", "rest", "run", "long"]
    assert d["min_run_days"] == 4 and d["quality_types"] is None
    assert d["ai_refine_enabled"] is True and d["ai_read_notes"] is True
    assert validate_drafting_settings(d) is None


def test_saved_roles_untouched():
    class Row:
        phase = {"day_roles": ["strength", "strength", "quality", "run", "rest", "run", "long"]}
        peak_tss = None
    s = settings_from_row(Row())
    assert s["day_roles"] == Row.phase["day_roles"]
    assert s["min_run_days"] == 4


@pytest.mark.parametrize("draft,field", [
    ({"day_roles": ["run"] * 6}, "day_roles"),
    ({"day_roles": ["quality+run"] + ["run"] * 6}, "day_roles"),
    ({"day_roles": ["strength_a+strength_b"] + ["run"] * 6}, "day_roles"),
    ({"day_roles": ["bogus"] + ["run"] * 6}, "day_roles"),
    ({"day_roles": ["quality"] * 3 + ["run"] * 4}, "day_roles"),
    ({"min_run_days": 2}, "min_run_days"),
    ({"min_run_days": 7}, "min_run_days"),
    ({"quality_types": []}, "quality_types"),
    ({"quality_types": ["Fartlek"]}, "quality_types"),
    ({"ai_refine_enabled": "yes"}, "ai_refine_enabled"),
])
def test_422_messages(draft, field):
    err = validate_drafting_settings(draft)
    assert err and err["field"] == field and err["error"]


def test_valid():
    assert validate_drafting_settings({"day_roles": ["quality+strength_b"] + ["run"] * 6,
                                       "min_run_days": 6, "quality_types": ["Threshold", "Race pace"]}) is None


def test_drafting_effect():
    s = merge_v3_settings(None)
    assert drafting_effect(s, 250)["summary"] == "2 quality days from 250 TSS"
    assert drafting_effect(s, 200)["quality_days"] == 1


def test_default_layout_drafts_double():
    from datetime import date
    from backend.services import week_draft
    assert week_draft._role_for_day(V3_PLAN_DEFAULTS["day_roles"], 1) == "quality"
    assert week_draft._has_strength(V3_PLAN_DEFAULTS["day_roles"], 1)
    assert not week_draft._has_strength(V3_PLAN_DEFAULTS["day_roles"], 3)
