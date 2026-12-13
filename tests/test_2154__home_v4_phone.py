"""#2154 K-7: phone layout of Home v4 (board 16g). Static contracts, in-process."""
import re
from pathlib import Path

HTML = Path("frontend/pages/v2-home.html").read_text()
CSS = Path("frontend/css/home-v4.css").read_text()
MOTION_CSS = Path("frontend/css/home-v4-motion.css").read_text()
MOTION_JS = Path("frontend/js/home-v4-motion.js").read_text()
ORDER = ["h4-chips", "h4-kpis", "your-days", "next-race", 'id="week"', 'id="checkin"', 'id="signal"', 'id="load"', 'id="trend"', 'id="anchors"', 'id="results"']


def test_phone_section_order():  # Acceptance: order matches board 16g
    pos = [HTML.index(k) for k in ORDER]
    assert pos == sorted(pos)


def test_phone_kpis_two_by_three():
    assert "@media (max-width:640px)" in CSS and ".h4-c2{grid-column:span 6}" in CSS
    assert HTML.count("h4-kpi h4-c2") == 6


def test_touch_targets_and_no_hscroll():  # Acceptance: no horizontal scroll, >=40px targets
    tail = CSS.split("#2154")[1]
    assert "min-height:40px" in tail and "overflow-x:hidden" in tail
    assert ".h4-pills{flex:0 0 100%" in tail


def test_spotlight_off_on_touch():
    assert "(pointer: fine)" in MOTION_JS and "(pointer:fine)" in MOTION_CSS


def test_no_text_under_11px_and_budgets():
    assert not re.search(r"font-size:(\d|10)(\.\d+)?px", CSS)
    assert len(CSS.split('#2154')[1].encode()) < 1000  # phone block stays small; total home CSS overage is pre-existing (see PR)
