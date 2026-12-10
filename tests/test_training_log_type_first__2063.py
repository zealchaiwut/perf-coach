"""Issue #2063 — Log calendar/list: type-first labels, states, list clean-up (static FE contract)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "frontend/js/v2-training-log.js").read_text()
CSS = (ROOT / "frontend/css/v3.css").read_text()
SC = (ROOT / "frontend/js/lib/session-card.js").read_text()


def test_card_label_is_type_not_source():
    body = SC[SC.index("function typeLabel"):SC.index("function typeClass")]
    for w in ("Strength", "Intervals", "Easy", "Long", "Tempo", "Race", "Plyo", "Mobility"):
        assert "'%s'" % w in body
    for bad in ("SUPPORT", "COACH", "LOCKED"):
        assert bad not in body
    assert "item.who ||" not in JS


def test_source_icon_and_states():
    assert "function sourceHtml" in SC
    for k in ("coach", "mine", "strava", "stryd"):
        assert k + ":" in SC[SC.index("var SRC"):SC.index("var DONE")]
    for st in ("sc--done", "sc--planned", "sc--draft", "sc--missed", "sc--skipped"):
        assert st.replace("sc--", "") in SC
    css = CSS
    assert ".sc--draft{" in css and "dashed" in css.split(".sc--draft{")[1][:80]


def test_list_has_no_visible_percent():
    assert "rv-session-share-pct" not in JS
    assert "% share of week" in JS


def test_over_target_amber_and_one_row_legend():
    assert re.search(r"rv-month-target-bar--over > span \{ background: #f5b82e", CSS)
    assert "flex-wrap: nowrap" in CSS and "font-size: 12px" in CSS


def test_missed_rows_keep_log_late_and_skip():
    assert "data-log-late" in JS and "data-plan-skip" in JS
