"""#2060 — compact review card with carousel dots. Static, no HTTP."""
import re
from pathlib import Path

R = Path(__file__).resolve().parents[1]
JS = (R / "frontend/js/v3-log-review.js").read_text()
CSS = (R / "frontend/css/v3.css").read_text()


def test_card_is_white_with_lime_left_edge_not_green_fill():
    m = re.search(r"\.v3-review \{[^}]*\}", CSS).group(0)
    assert "background: #fff" in m and "border-left: 4px solid #e4ff52" in m
    assert "#f7ffe8" not in m


def test_lines_and_plan_match_copy():
    assert "Matched " in JS and "Unplanned" in JS and "/km" in JS and "TSS" in JS
    assert "to review</span>" not in JS  # no text count chip


def test_type_rpe_note_done_on_one_row_and_skip_text_button():
    row = JS[JS.index('class="v3-rv-row"'):JS.index("v3-rv-foot")]
    for k in ("v3-review-type", "v3-review-rpe", "v3-review-notes", "Done · next"):
        assert k in row
    assert "v3-rv-skip" in JS and "Skip review" in JS


def test_dots_max_seven_plus_n_click_keys_swipe():
    assert "MAXDOTS = 7" in JS and ">+" in JS and "queue.length - MAXDOTS" in JS
    assert "data-dot" in JS and "ArrowLeft" in JS and "ArrowRight" in JS
    assert "touchstart" in JS and "touchend" in JS


def test_all_reviewed_collapse_two_seconds():
    assert "All reviewed" in JS and "2000" in JS
    assert "finishing = queue.length === 0" in JS
