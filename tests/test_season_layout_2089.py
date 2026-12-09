"""Issue #2089: Season layout order, labels >= 11px, done tick, one-line footer."""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
JS = (REPO / "frontend/js/v3-season.js").read_text()
CSS = (REPO / "frontend/css/v3.css").read_text()


def _fn(name):
    i = JS.index("function " + name)
    return JS[i:JS.index("\n  function ", i + 10)]


def test_plan_card_full_width_before_split():
    body = _fn("renderSeason")
    assert body.index("renderPlanCard(") < body.index('class="v3-v4-split"')
    split = body[body.index('class="v3-v4-split"'):]
    assert split.index("renderRaceList()") < split.index("renderRaceDetail(")


def test_split_is_5_7_and_stacks_on_mobile():
    assert "grid-template-columns: minmax(0, 5fr) minmax(0, 7fr)" in CSS
    mobile = CSS[CSS.index("v3-v4-split { grid-template-columns: 1fr; }") - 60:][:900]
    assert ".v3-v4-split { grid-template-columns: 1fr; }" in mobile
    assert "overflow-x: auto" in mobile and ".v3-plan-svg { min-width" in mobile


def test_no_svg_text_under_11px_in_season_card():
    for name in ("renderTimeline", "renderPlanChart", "renderEstimateChart"):
        for m in re.findall(r'font-size="([\d.]+)"', _fn(name)):
            assert float(m) >= 11, (name, m)


def test_done_overlay_is_thin_tick_with_label_above_bar():
    body = _fn("renderPlanChart")
    assert 'stroke-width="1.5"' in body.split("v3-done-mark")[1].split("</line>")[0]
    assert "done of" in body  # tooltip keeps full phrase
    lab = body.split("v3-done-lab")[1].split("</text>")[0]
    assert 'text-anchor="middle"' in lab and "yDone - 8" in lab
    assert "x + barW + 7" not in body


def test_footer_one_line():
    body = _fn("renderOutcome")
    assert 'join(" · ")' in body and "Race-day TSB" in body
    assert "<ul" not in body
    assert "white-space: nowrap" in CSS.split(".v3-outcome-stats")[1].split("}")[0]
