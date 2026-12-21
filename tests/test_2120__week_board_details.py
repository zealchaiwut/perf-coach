"""#2120 week board details: empty-day copy, next-week strip, subtitle, rules action, kept drafts."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "frontend/js/v2-plan-week-board.js").read_text()
TP = (ROOT / "frontend/js/v2-training-plan.js").read_text()
MAIN = (ROOT / "backend/main.py").read_text()


def test_no_rest_day_text_on_board():
    assert "'Rest day'" not in JS
    assert "rest_placeholder ?" not in JS


def test_empty_day_copy_past_today_future():
    assert "past ? 'Nothing done' : (isToday ? '' : 'Free day')" in JS
    assert "wk-empty--faint" in JS


def test_next_week_strip_hidden_when_empty_and_no_dashes():
    assert "viewingNext && !has" in JS
    assert "wk-dash" not in JS


def test_subtitle_uses_board_line_not_also_planned():
    assert "also planned" not in TP
    assert "[phase, rel, raceBit]" in JS


def test_failing_rule_has_add_strength_action():
    assert "v2-rule-add-strength" in JS and "+ Add strength" in JS
    assert "c.key === 'strength' && !c.ok" in JS  # #2279: the check line comes from week_checks; the button stays on a failing strength check


def test_duplicated_draft_stays_draft():
    assert re.search(r'status="draft" if psrc == "draft" else "planned"', MAIN)
