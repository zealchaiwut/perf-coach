"""#2263 R-4: week km totals come from the payload owner; header moved actions."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from backend.services import week_view as wv
from tests.test_2112__week_payload_parity import _build

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/js/v2-plan-week-board.js").read_text()
CSS = (ROOT / "frontend/css/v3.css").read_text()


def test_km_totals_equal_sum_of_sessions():
    v, run, gym = _build()
    items = [i for d in v["days"] for i in d["items"]]
    drafts = [{"distance_km": 5.0}, {"distance_km": 7.25}, {"distance_km": None}]
    km = wv.week_km_totals(items, drafts)
    assert km["done"] == round(sum(i["distance_km"] or 0 for i in items if i.get("workout_id")), 1) == 8.0
    assert km["planned"] == round(sum(i["distance_km"] or 0 for i in items
                                      if not i.get("workout_id") and i["status"] == "planned" and i["kind"] != "race"), 1)
    assert km["draft"] == 12.2 or km["draft"] == 12.3


def test_header_actions_moved_to_more():
    assert "Add session" not in JS and "v2-week-new" not in JS
    assert ">Draft the week<" in JS and "Draft the rest of the week" not in JS
    menu = JS[JS.index("var menu ="):JS.index("function num(")]
    for s in ("v3-draft-accept-all", "v3-draft-discard", "v2-coach-import-open", "v2-show-skipped", "Show skipped"):
        assert s in menu
    assert 'type="checkbox" id="v2-show-skipped"' not in JS
    assert "v3-draft-keep-all" not in JS


def test_bar_colours_match_legend():
    assert "#0F4C81" in CSS and "#3A8FB7" in CSS
    for c in ("wk-bar-done", "wk-sw--done", "wk-kbar-done", "wk-sw--kdone", "wk-kbar-draft", "wk-sw--kdraft"):
        assert c in CSS
    assert "wk-kbar-done" in JS and "wk-sw--kdone" in JS and "data.km" in JS
