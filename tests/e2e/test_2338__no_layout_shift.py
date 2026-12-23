"""#2338 AC2: Playwright (in-process): the Week board does not move after first paint when the season strip loads late."""
import pytest

pw = pytest.importorskip("playwright.sync_api")
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_strip_reserves_height():
    css = (ROOT / "frontend/css/v3.css").read_text()
    assert "#v3-week-strip { min-height:" in css


def test_board_does_not_shift_when_strip_fills():
    css = (ROOT / "frontend/css/v3.css").read_text()
    html = ('<style>%s</style><div id="v3-week-strip"></div><div id="board" style="height:50px">board</div>' % css)
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:  # browser binary missing
            pytest.skip(str(e))
        pg = b.new_page()
        pg.set_content(html)
        y0 = pg.evaluate("document.getElementById('board').getBoundingClientRect().top")
        pg.evaluate("document.getElementById('v3-week-strip').innerHTML='<div class=\"rv-card wk-strip-card\" style=\"height:150px\">strip</div>'")
        y1 = pg.evaluate("document.getElementById('board').getBoundingClientRect().top")
        b.close()
    assert y0 == y1
