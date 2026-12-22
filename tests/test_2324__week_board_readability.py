"""#2324 week board readability: payload text owner + JS layout only."""
from pathlib import Path
from backend.services.week_targets import _bar

JS = (Path(__file__).resolve().parent.parent / "frontend/js/v2-plan-week-board.js").read_text()


def test_bar_text_over_target():
    assert _bar(27.1, 0, 0, 22, "km", 1)["text"] == "27.1 / 22 km · 5.1 over"


def test_bar_text_to_go_tss():
    assert _bar(205, 0, 0, 264, "TSS", 0)["text"] == "205 / 264 TSS · 59 to go"


def test_bar_text_shows_components_only_above_zero():
    b = _bar(6.2, 0, 21.0, 22, "km", 1)
    assert b["text"].startswith("6.2 done · 21 draft / 22 km")
    assert "planned" not in b["text"]


def test_tooltip_has_breakdown_and_draft_key():
    t = _bar(6.2, 0, 21.0, 22, "km", 1)["tooltip"]
    assert "6.2 done" in t and "draft" in t.lower() and "striped" in t


def test_js_lays_out_checks_list_and_why_block():
    assert 'class="wk-rules"' in JS and "<li class=\"wk-rule\"" in JS
    assert "Why this draft" in JS and "<blockquote" in JS and "Show all" in JS
    assert "b.text" in JS and "b.tooltip" in JS
