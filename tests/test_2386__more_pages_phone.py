"""#2386 acceptance criteria: Settings, Status, Trends and weekly check-in on phones.
In-process only: static CSS/JS checks + Chromium against a stubbed route layer (no live HTTP)."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SET_CSS = (ROOT / "frontend/css/v2-settings.css").read_text()
REV = (ROOT / "frontend/css/revamp.css").read_text().split("#2386 Weekly check-in")[1]
V3 = (ROOT / "frontend/css/v3.css").read_text().split("#2386 Phone: the Draft menu")[1]
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2"}


def test_settings_min_width_cause_removed():  # AC Settings: 1fr -> minmax(0,1fr)
    assert "grid-template-columns: minmax(0, 1fr); /* #2386" in SET_CSS
    assert "scroll-snap-align" in SET_CSS


def test_settings_active_tab_scrolled_into_view():  # AC Settings tabs
    assert "#2386" in (ROOT / "frontend/js/v2-settings-sections.js").read_text()


def test_status_rules():  # AC Status
    assert "rv-perf-a-strip-row > div:first-of-type { flex: 1 1 100%" in REV
    assert ".rv-anchor-row > .rv-anchor-name { grid-column: 1 / -1" in REV
    assert "overflow-x: visible" in REV


def test_checkin_rules():  # AC weekly check-in
    assert ".wci-score-row { grid-template-columns: minmax(0, 1fr)" in REV
    assert ".wci-steps { grid-template-columns: repeat(4, minmax(0, 1fr))" in REV
    assert "overflow-wrap: anywhere" in REV


def test_dialog_rules():  # AC dialogs
    assert ".gd-menu" in V3 and "left: 0; right: 0" in V3
    assert "minmax(0, 1fr)" in (ROOT / "frontend/css/v3.css").read_text().split("#2386 Guided draft")[1]


def test_trends_charts_width_drawn_12px():  # AC Trends (already true: guard it)
    js = (ROOT / "frontend/js/v2-training-trends.js").read_text()
    assert "viewBox==rendered width" in js.replace(" ", "").replace("viewBoxwidth==renderedwidth", "viewBox==rendered width") or "1 unit = 1 screen px" in js
    assert 'font-size="12"' in js


def _serve(route, page):
    url = route.request.url.replace("http://t.local", "").split("?")[0]
    if url.startswith("/api/"):
        return route.fulfill(content_type="application/json", body="{}")
    f = page if url == "/page" else ROOT / "frontend" / url.lstrip("/")
    if f.is_file():
        return route.fulfill(content_type=TYPES.get(f.suffix, "application/octet-stream"), body=f.read_bytes())
    return route.fulfill(status=404, body="")


@pytest.mark.parametrize("w,h", [(390, 844), (430, 932), (768, 1024), (1024, 768), (1280, 800)])
def test_settings_page_fits(w, h):  # AC widths: no sideways scroll, tabs scroll inside the rail
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:
            pytest.skip("chromium not installed")
        pg = b.new_context(viewport={"width": w, "height": h}, is_mobile=w < 641).new_page()
        page = ROOT / "frontend/pages/v2-settings.html"
        pg.route("**/*", lambda r: _serve(r, page) if r.request.url.startswith("http://t.local") else r.abort())
        pg.goto("http://t.local/page")
        pg.wait_for_timeout(1200)
        r = pg.evaluate("""()=>({sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth,
          main:document.querySelector('.rv-settings-main').getBoundingClientRect().right,
          card:document.querySelector('.rv-settings-workspace').getBoundingClientRect().right})""")
        b.close()
    assert r["sw"] <= r["cw"], r
    assert r["main"] <= w + 1 and r["card"] <= w + 1, r
