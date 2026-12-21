"""#2262 Plan settings drawer: one control per value, short day roles, draft + explicit save."""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
JS = (REPO / "frontend/js/v3-season.js").read_text()
CSS = (REPO / "frontend/css/v3.css").read_text()
PAGE = (REPO / "frontend/pages/v2-performance.html").read_text()


def _drawer_src() -> str:
    a = JS.index("var ROLE_SHORT")
    b = JS.index("function findRaceForModal")
    return JS[a:b]


def test_each_dual_value_has_its_own_stepper():
    src = _drawer_src()
    for key in ("easier_every", "easier_pct", "b_mini_taper_days", "b_mini_taper_pct",
                "strength_count", "plyo_count", "a_taper_factors"):
        assert key in src, key
    # no combined labels any more
    assert '" plyo"' not in src and '" + " + (s.plyo' not in src
    assert "rd · −" not in src and '" weeks · "' not in src and '" d · −"' not in src


def test_each_step_button_has_a_distinct_id_and_clear_label():
    src = _drawer_src()
    for sid in ("v3-ez-every", "v3-ez-pct", "v3-ataper-weeks", "v3-btaper-days",
                "v3-btaper-pct", "v3-str", "v3-plyo"):
        assert sid in src, sid
    assert "data-taper-week" in src and "aria-label" in src


def test_day_role_chips_short_labels_tooltip_aria_one_row():
    src = _drawer_src()
    for short in ("Str", "Qual", "Easy", "Long", "Rest"):
        assert '"' + short + '"' in src
    assert 'title="' in src and "aria-label" in src
    assert re.search(r"\.v3-days\s*\{[^}]*repeat\(7,\s*minmax\(0,\s*1fr\)\)", CSS)


def test_sticky_footer_with_save_and_cancel():
    src = _drawer_src()
    assert "Save and update plan" in src
    assert "Cancel" in src
    assert re.search(r"\.v3-drawer-foot\s*\{[^}]*position:\s*sticky", CSS)


def test_draft_until_save_and_inline_confirm_on_dirty_close():
    src = _drawer_src()
    assert "V2InlineConfirm.ask" in src
    assert "isDraftDirty" in src
    assert "confirm(" not in src.replace("V2InlineConfirm", "").replace("inlineConfirm", "")
    # steppers must not mutate the shared settings object (draft only)
    step = JS[JS.index("function stepSetting"):JS.index("function paintSettingsLabels")]
    assert "state.settings.settings" not in step


def test_save_applies_once():
    src = JS[JS.index("function saveSettings"):JS.index("function findRaceForModal")]
    assert "saving" in src


def test_page_loads_inline_confirm():
    assert "inline-confirm.js" in PAGE
    assert PAGE.index("inline-confirm.js") < PAGE.index("v3-season.js")
