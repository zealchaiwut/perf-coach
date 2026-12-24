"""Issue #2089: Season layout order, labels >= 11px, done tick, one-line footer."""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
JS = (REPO / "frontend/js/v3-season.js").read_text()
CSS = (REPO / "frontend/css/v3.css").read_text()


STRIP = (REPO / "frontend/js/v3-season-strip.js").read_text()  # #2279: renderPlanChart is the shared component


def _fn(name):
    src = STRIP if name == "renderPlanChart" else JS
    i = src.index("function " + name)
    j = src.find("\n  function ", i + 10)
    return src[i:j if j != -1 else len(src)]


def test_plan_card_full_width_before_split():
    body = _fn("renderSeason")
    assert body.index("renderPlanCard(") < body.index('class="v3-v4-cols"')  # #2358: two columns below the chart
    split = body[body.index('class="v3-v4-cols"'):]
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
    assert 'stroke-width="1.5"' in body and 'stroke="#FF6F3C"' in body
    assert "done of" in body  # tooltip keeps full phrase
    assert "top - 10" in body and 'text-anchor="middle"' in body
    assert "x + barW + 7" not in body


def test_footer_one_line():
    body = _fn("renderOutcome")
    assert 'join(" · ")' in body and "Race-day TSB" in body
    assert "<ul" not in body
    assert "white-space: nowrap" in CSS.split(".v3-outcome-stats")[1].split("}")[0]


# ---- #2358 (board 24d) static contracts -------------------------------------------------------------------------
def test_2358_readiness_slot_between_figures_and_chart():
    body = _fn("renderRaceDetail")
    assert body.index("tiles +") < body.index("data-readiness-slot") < body.index("chart + goalCheck")


def test_2358_columns_fixed_width_16px_and_mobile_order():
    css = CSS[CSS.index("#2358 Season board 24d"):]
    assert "grid-template-columns: minmax(0, 5fr) minmax(0, 7fr)" in css and "gap: 16px" in css
    assert "display: contents" in css  # under 1000 px the two columns collapse into one ordered stack


def test_2358_gap_chart_clamped_220_420():
    assert "GAP_MIN = 220, GAP_MAX = 420" in JS
