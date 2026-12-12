"""Issue #2129 — + Exercise picker: suggestions by section type, defaults on insert, Form+JSON tabs. In-process only."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/js/v2-session-editor.js").read_text()
CSS = (ROOT / "frontend/css/session-editor.css").read_text()


def test_suggestion_groups_by_section_type():
    m = re.search(r"var SUGGEST_GROUPS = \{(.*?)\};", JS, re.S).group(1)
    for typ, groups in {
        "warmup": ["warmup"], "straight": ["heavy_compound", "standalone", "accessories"],
        "superset": ["superset", "accessories"], "interval": ["plyo", "emom", "bodyweight", "isometric"],
        "emom": ["plyo", "emom", "bodyweight", "isometric"], "circuit": ["plyo", "emom", "bodyweight", "isometric"],
        "cooldown": ["cooldown", "stretch"],
    }.items():
        row = re.search(typ + r": \[(.*?)\]", m).group(1)
        assert re.findall(r"'(\w+)'", row) == groups, typ


def test_picker_has_two_groups_keyboard_add_and_focus():
    assert "'Suggested for '" in JS and "'All exercises'" in JS
    for k in ("ArrowDown", "ArrowUp", "Enter", "Escape"):
        assert "'%s'" % k in JS
    assert "Add “" in JS
    assert "qi.focus()" in JS
    assert "focus_tags" in JS and "race_week_safe" in JS and "race week" in JS


def test_form_tab_uses_picker_not_placeholder_row():
    assert "New exercise" not in JS
    assert "pickerOpen(+add, b)" in JS
    assert "data-f-ex" in JS and "auto: true" in JS


def test_insert_uses_pool_defaults_not_fixed_3x8():
    assert "setsFromDefaults(x)" in JS and "default_sets" in JS and "default_load" in JS and "time_s" in JS


def test_picker_css_and_min_font():
    assert ".se-pk-d" in CSS and "monospace" in CSS
    for m in re.finditer(r"\.se-pk[^{]*\{[^}]*font-size:\s*(\d+(?:\.\d+)?)px", CSS):
        assert float(m.group(1)) >= 11


def test_library_endpoint_supplies_picker_fields():
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.services import revamp_planned_editor as m
    assert "race_week_safe" in Path(m.__file__).read_text()
    assert m.pattern_focus_of({"pattern_subtype": "Lower body strength"}) == "lower"
    assert m.pattern_focus_of({"pattern_name": "Upper push"}) == "upper"
    assert m.pattern_focus_of({}) == ""
    src = Path(m.__file__).read_text()
    for k in ("groups", "focus_tags", "default_sets", "default_reps", "default_load", "race_week_safe"):
        assert '"%s"' % k in src
    assert TestClient(app).get("/api/exercises/library").status_code == 401


def test_session_focus_reads_plan_pattern_in_js():
    assert "c.pattern_focus" in JS and "S.name" in JS
    assert '"pattern_focus"' in Path(__import__("backend.services.revamp_planned_editor", fromlist=["x"]).__file__).read_text()
