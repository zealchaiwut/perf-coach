"""#2154 K-7: phone layout of Home v4 (board 16g). Static contracts, in-process."""
import re
from pathlib import Path

HTML = Path("frontend/pages/v2-home.html").read_text()
CSS = "".join(Path(f"frontend/css/{n}.css").read_text() for n in ("home-v4", "home-v4-lower"))  # #2155: CSS merged/minified across files
MOTION_CSS = Path("frontend/css/home-v4-motion.css").read_text()
MOTION_JS = Path("frontend/js/home-v4-motion.js").read_text()
ORDER = ["h4-chips", "h4-kpis", "your-days", 'id="checkin"', 'id="week"', "next-race", 'id="signal"', 'id="load"', 'id="trend"', 'id="anchors"', 'id="results"']


def test_phone_section_order():  # Acceptance: order matches board 16g, then 26c (#2389: today, week, race)
    pos = [HTML.index(k) for k in ORDER]
    assert pos == sorted(pos)


def test_phone_kpis_two_by_three():
    assert "@media (max-width:640px)" in CSS and ".h4-c2{grid-column:span 6}" in CSS
    assert HTML.count("h4-kpi h4-c2") == 5  # #2389: weight tile removed


def test_touch_targets_and_no_hscroll():  # Acceptance: no horizontal scroll, >=40px targets
    tail = CSS
    assert "min-height:40px" in tail and "overflow-x:hidden" in tail
    assert ".h4-pills{flex:0 0 100%" in tail


def test_spotlight_off_on_touch():
    assert "(pointer: fine)" in MOTION_JS and "(pointer:fine)" in MOTION_CSS


def test_no_text_under_11px_and_budgets():
    assert not re.search(r"font-size:(\d|10)(\.\d+)?px", CSS)
    assert len((CSS + MOTION_CSS).encode()) < 15 * 1024  # #2155: total Home CSS budget now met
