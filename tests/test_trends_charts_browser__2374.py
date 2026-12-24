"""#2374 browser check at 1440/1024/390: axis text >= 12px, no line leaves its chart.

Needs a running app + test user (never the owner's data):
  TRENDS_BROWSER_BASE_URL=http://127.0.0.1:PORT TRENDS_BROWSER_USER=... TRENDS_BROWSER_PASS=... pytest ...
Skipped otherwise (tests must not make live HTTP calls by default).
"""
import os

import pytest

BASE = os.environ.get("TRENDS_BROWSER_BASE_URL")
pytestmark = pytest.mark.skipif(not BASE, reason="set TRENDS_BROWSER_BASE_URL to run the browser check")

JS = """()=>{const o={small:0,leak:0};document.querySelectorAll('#v2-trends-host svg').forEach(s=>{
 const sb=s.getBoundingClientRect(),k=sb.width/(s.viewBox.baseVal.width||sb.width);
 s.querySelectorAll('text').forEach(t=>{if(parseFloat(getComputedStyle(t).fontSize)*k<11.9)o.small++});
 s.querySelectorAll('polyline').forEach(l=>{const b=l.getBoundingClientRect();
  if(b.left<sb.left-1||b.right>sb.right+1||b.top<sb.top-1||b.bottom>sb.bottom+1)o.leak++})});return o}"""


@pytest.mark.parametrize("width", [1440, 1024, 390])
def test_trends_axis_text_and_lines(width):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": width, "height": 900})
        pg.goto(BASE + "/login")
        pg.fill("input[name=username],#username", os.environ["TRENDS_BROWSER_USER"])
        pg.fill("input[type=password]", os.environ["TRENDS_BROWSER_PASS"])
        pg.keyboard.press("Enter")
        pg.wait_for_timeout(1500)
        pg.goto(BASE + "/v2/training/trends?range=26w")
        pg.wait_for_timeout(2500)
        r = pg.evaluate(JS)
        b.close()
    assert r == {"small": 0, "leak": 0}
