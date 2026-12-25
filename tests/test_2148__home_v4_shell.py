"""#2148 K-1: Home v4 shell. Static contracts + in-process payload helpers (no live HTTP)."""
import re
from pathlib import Path

from backend.services import home_kpi_lines as kl
from backend.services import revamp_home as rh

R = Path(".")
HTML = (R / "frontend/pages/v2-home.html").read_text()
JS = (R / "frontend/js/home-v4.js").read_text()
MOTION_JS = (R / "frontend/js/home-v4-motion.js").read_text()
CSS = "".join((R / f"frontend/css/{n}.css").read_text() for n in ("home-v4", "home-v4-lower"))  # #2155: merged across files
MCSS = (R / "frontend/css/home-v4-motion.css").read_text()


def test_grid_rows_and_order():
    ids = re.findall(r'<section class="[^"]*" id="([a-z-]+)"', HTML)
    assert ids == ["your-days", "checkin", "week", "next-race", "signal", "load", "trend", "anchors", "results"]
    for span in ("h4-r3a{grid-column:span 7}", "h4-r3b{grid-column:span 5}", "h4-r5a{grid-column:span 5}",
                 "h4-r5b{grid-column:span 4}", "h4-r5c{grid-column:span 3}", "h4-r6a{grid-column:span 6}"):
        assert span in CSS
    assert "repeat(12,minmax(0,1fr))" in CSS and "h4-c2{grid-column:span 6}" in CSS  # 2 x 3 phone


def test_skeletons_have_final_sizes_and_old_markup_removed():
    assert HTML.count('class="h4-card h4-kpi h4-c2"') == 5  # #2389: weight tile removed
    assert "min-height:132px" in CSS and ".h4-slot{min-height" in CSS
    assert "v3-home" not in HTML and "rv-home-today" not in HTML
    assert not (R / "frontend/js/v3-home.js").exists()


def test_single_request_no_chart_lib_no_dialogs():
    # #2170: one fetch call site, two parts (fast first paint, then slow) of the same endpoint
    assert JS.count("fetch(url") == 1
    assert "/api/home/revamp?part=fast" in JS and "/api/home/revamp?part=slow" in JS
    assert "If-None-Match" in JS and "visibilitychange" in JS and "setInterval" not in JS
    assert not re.search(r"\b(alert|confirm|prompt)\(", JS)
    assert "chart.js" not in HTML.lower() and "chart.js" not in JS.lower()


def test_motion_budget_and_rules():
    assert len(JS.encode()) + len(MOTION_JS.encode()) < 30 * 1024
    assert len((CSS + MCSS).encode()) < 15 * 1024
    assert MOTION_JS.count('addEventListener("pointermove"') == 1 and "requestAnimationFrame" in MOTION_JS
    assert "@property --h4n" in MCSS and "stroke-dashoffset" in MCSS and "conic-gradient" in MCSS
    assert "prefers-reduced-motion" in MCSS and "prefers-reduced-motion" in MOTION_JS
    assert "radial-gradient(#fff2" in MCSS  # dot texture
    assert not re.search(r"font-size:\s*(\d|10)(\.\d+)?px", CSS + MCSS)


def test_no_calculation_in_browser():
    for bad in ("Math.round(d", "ctl", "atl", "tsb", "/ 7", "pace"):
        assert bad not in JS, bad


def test_signed_and_kpi_lines():
    assert kl.signed(5) == "+5" and kl.signed(-0.4, 1) == "−0.4" and kl.signed(0) == "0"
    k = {
        "fitness": {"trend": [{"value": 33}, {"value": 38}]},
        "fatigue": {"trend": [{"value": 40}, {"value": 37}]},
        "freshness": {"line": "balanced · ready to race"},
        "week": {"totals": {"done_tss": 107, "target_tss": 196, "km": 11.8}, "race_planned_tss": 121},
        "race": {"priority": "B", "days_to_race": 8, "goal_label": "1:55:00", "estimate": {"est_sec": 7100}},
        "weight": {"seven_day_avg_kg": 68.3, "weekly_rate_kg": -0.4, "sparkline_6w": [{"value": 68.7}]},
    }
    L = kl.kpi_lines(k)
    assert L["fitness"] == "+5 in 1 weeks" and L["fatigue"] == "easing"
    assert L["week"] == {"sub": "11.8 km · race 121 apart", "of": 196, "pct": 55}
    assert L["race"]["sub"] == "open the race" and L["race"]["pct"] == 82
    assert L["weight"]["sub"] == "−0.4 kg this week"


def test_header_section_registered():
    assert rh.HOME_V4_SECTIONS[0] == "header"
