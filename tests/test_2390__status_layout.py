"""#2390 Status: clear order and no scroll bars. In-process only, no live HTTP."""
import re
from pathlib import Path

from backend.services import focus_ranking as fr

R = Path(__file__).resolve().parent.parent
JS = (R / "frontend/js/v2-performance.js").read_text()
HTML = (R / "frontend/pages/v2-performance.html").read_text()
CSS = (R / "frontend/css/revamp.css").read_text()


def _axes(**scores):
    return [{"axis": k, "score": v, "stale": False, "never_measured": v is None}
            for k, v in scores.items()]


def test_work_on_first_then_profile():  # AC 1
    assert HTML.index('id="v2-perf-states"') < HTML.index('id="v2-perf-status"')
    assert HTML.index('id="v2-perf-status"') < HTML.index('id="v2-perf-axis-details"')


def test_axis_detail_blocks_and_value_axis():  # AC 2
    for s in ("How it is measured", "What moves it", "data-axis-score", "rv-spark-y", "yTicks"):
        assert s in JS
    assert "[hi, (hi + lo) / 2, lo]" in JS  # three axis values


def test_room_to_grow_is_backend_owned_plain_words():  # AC 3
    out = fr.rank_axes(_axes(economy=26, endurance=42, speed=52, strength=23, power_to_weight=90,
                             durability=None, mobility=None), 42.2)
    assert out["focus"]["room_pct"] == 100
    pcts = [w["room_pct"] for w in out["why_not"] if w["weighted_gap"] is not None]
    assert pcts and all(0 <= p <= 100 for p in pcts)
    assert all(w["room_pct"] is None for w in out["why_not"] if w["weighted_gap"] is None)
    assert "Room to grow, by weight in your race." in JS
    assert " and not the others" in JS


def test_not_measured_one_action_each_and_targets_exist():  # AC 4
    block = JS.split("var NEED_ACTIONS")[1].split("};")[0]
    hrefs = re.findall(r'href: "([^"]+)"', block)
    assert "/v2/settings#thresholds" in hrefs and "/v2/training/plan" in hrefs
    assert "/v2/training/log?log=strength" in hrefs
    assert "drawer: true" in block  # mobility opens the test form
    assert "Needs a measurement" in JS


def test_not_measured_pages_are_served(client=None):  # AC 9 (routes, in-process)
    from fastapi.testclient import TestClient
    from backend.main import app
    c = TestClient(app, follow_redirects=False)
    for path in ("/v2/settings", "/v2/training/plan", "/v2/training/log"):
        assert c.get(path).status_code in (200, 302, 303, 307)  # login redirect is fine, never 404/500


def test_anchor_rows_no_scroll_edit_behind_button():  # AC 5
    fn = JS.split("function renderAnchors")[1].split("function applyAnchors")[0]
    for s in ("Log a lift", "rv-anchor-bar", "target", "data-anchor-edit", "hidden"):
        assert s in fn
    assert "data-anchor-dec" not in fn  # no stepper clutter
    tail = CSS.split("/* #2390")[1]
    assert "overflow: visible" in tail
    assert "overflow-x: auto" not in tail


def test_readiness_open_first_done_closed_and_linked():  # AC 6
    fn = JS.split("function renderReadiness")[1].split("function applyReadiness")[0]
    assert fn.index("rows +") < fn.index("doneBlock;")
    assert "<details" in fn and "data-readiness-link" in fn
    assert "readiness=1" in fn  # links to the sprint-BB owner instead of repeating it


def test_cards_in_row_equal_height_css():  # AC 7, 8
    assert "align-items: stretch" in CSS
    assert "rv-anchor-item { flex: 1" in CSS
    assert "overflow-x: auto" not in CSS.split("/* #2390")[1]
