"""#2382 acceptance criteria: three breakpoints, one phone page frame, no sideways scroll on every v2 page.
In-process only: pages and scripts are served from disk through a stubbed API (no live HTTP)."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CSS = ROOT / "frontend/css"
V2V3_CSS = ["revamp", "v3", "v2-settings", "run-detail-v4", "session-drawer", "session-editor",
            "home-v4", "home-v4-days", "home-v4-lower", "home-v4-checkin", "v3-log-review"]
PAGES = sorted((ROOT / "frontend/pages").glob("v2-*.html"))
ALLOWED = {640, 641, 1024, 1025}


def _media_widths():
    out = []
    for f in V2V3_CSS:
        for m in re.finditer(r"@media[^{]*", (CSS / f"{f}.css").read_text()):
            out += [int(x) for x in re.findall(r"(?:min|max)-width:\s*(\d+)px", m.group(0))]
    return out


def test_breakpoints_documented_in_design_md():
    d = (ROOT / "DESIGN.md").read_text()
    assert "640" in d and "641" in d and "1024" in d and "1025" in d and "container quer" in d


def test_at_most_three_widths_in_v2_v3_styles():
    ws = set(_media_widths())
    assert ws <= ALLOWED, ws
    assert len({640 if w in (640, 641) else 1024 for w in ws}) <= 3


def test_phone_frame_12px_in_css():
    css = (CSS / "revamp.css").read_text()
    tail = css[css.index("#2382 page frame"):]
    assert "padding: 12px 12px 32px; gap: 12px" in tail and "padding: 12px;" in tail


def test_drawers_fill_screen_with_safe_area():
    tail = (CSS / "revamp.css").read_text().split("#2382 page frame")[1]
    assert "inset: 0" in tail and "100dvh" in tail and "env(safe-area-inset-bottom)" in tail
    for p in PAGES:
        assert "viewport-fit=cover" in p.read_text(), p.name


def test_home_bundle_css_in_sync():
    b = (CSS / "home-bundle.css").read_text()
    assert "#2382 page frame" in b or "@media (max-width: 640px)" in b


# --- real narrow windows in Chromium -------------------------------------------------
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}
ROUTES = {"v2-home": "/v2/home", "v2-training-plan": "/v2/training/plan", "v2-training-log": "/v2/training/log",
          "v2-training-trends": "/v2/training/trends", "v2-performance": "/v2/performance",
          "v2-weekly-check-in": "/v2/performance/check-in", "v2-settings": "/v2/settings"}
SIZES = [(360, 780), (390, 844), (430, 932), (768, 1024), (1024, 768), (1280, 800)]


def _serve(route, page_file):
    url = route.request.url.replace("http://t.local", "").split("?")[0]
    if url.startswith("/api/"):
        return route.fulfill(status=401, content_type="application/json", body=json.dumps({"detail": "x"}))
    f = page_file if url == "/page" else ROOT / "frontend" / url.lstrip("/")
    if f.is_file():
        return route.fulfill(content_type=TYPES.get(f.suffix, "application/octet-stream"), body=f.read_bytes())
    return route.fulfill(status=404, body="")


@pytest.mark.parametrize("page", [p for p in PAGES if p.stem in ROUTES], ids=lambda p: p.stem)
def test_no_sideways_scroll_and_nav_on_one_row(page):
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:
            pytest.skip("chromium not installed")
        for w, h in SIZES:
            ctx = b.new_context(viewport={"width": w, "height": h}, is_mobile=w < 641)
            pg = ctx.new_page()
            pg.route("**/*", lambda r, *_a, pf=page: _serve(r, pf) if r.request.url.startswith("http://t.local") else r.abort())
            pg.goto("http://t.local/page")
            pg.wait_for_timeout(500)
            r = pg.evaluate("""()=>{const de=document.documentElement;const nav=document.querySelector('.rv-tabnav');
              const a=nav&&nav.querySelector('li a'),g=document.getElementById('rv-sync-gear');
              return {sw:de.scrollWidth,cw:de.clientWidth,sameRow:!nav||!g||!a||Math.abs(a.getBoundingClientRect().top-g.getBoundingClientRect().top)<20}}""")
            ctx.close()
            assert r["sw"] <= r["cw"], (page.stem, w, r)
            if w <= 640:
                assert r["sameRow"], (page.stem, w)
        b.close()
