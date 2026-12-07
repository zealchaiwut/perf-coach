"""Issue #2063 — Log calendar/list: type-first labels, states, list clean-up (static FE contract)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "frontend/js/v2-training-log.js").read_text()
CSS = (ROOT / "frontend/css/v3.css").read_text()


def test_card_label_is_type_not_source():
    body = JS[JS.index("function cardTypeLabel"):JS.index("function whoChipHtml")]
    for w in ("Strength", "Intervals", "Easy", "Long", "Tempo", "Race", "Plyo", "Mobility"):
        assert "'%s'" % w in body
    for bad in ("SUPPORT", "COACH", "LOCKED"):
        assert bad not in body
    assert "var who = cardTypeLabel(item);" in JS
    assert "item.who ||" not in JS


def test_source_icon_and_states():
    assert "sourceIconHtml(item)" in JS
    for k in ("coach", "mine", "strava", "stryd"):
        assert k + ":" in JS[JS.index("SOURCE_ICONS"):JS.index("function sourceIconHtml")]
    assert "v3-state-badge" in JS and "v3-month-card--dim" in JS
    assert "v3-month-card--planned" in JS and "border-style: dashed" in (ROOT / "frontend/css/v3.css").read_text()


def test_list_has_no_visible_percent():
    assert "rv-session-share-pct" not in JS
    assert "% share of week" in JS


def test_over_target_amber_and_one_row_legend():
    assert re.search(r"rv-month-target-bar--over > span \{ background: #f5b82e", CSS)
    assert "flex-wrap: nowrap" in CSS and "font-size: 12px" in CSS


def test_missed_rows_keep_log_late_and_skip():
    assert "data-log-late" in JS and "data-plan-skip" in JS
