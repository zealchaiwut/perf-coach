"""#2384 acceptance criteria: Season on phones and tablets. In-process only: static checks + Chromium with a stubbed API (no live HTTP)."""
import hashlib
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "frontend/js/v3-season.js").read_text()
STRIP = (ROOT / "frontend/js/v3-season-strip.js").read_text()
CSS = (ROOT / "frontend/css/v3.css").read_text()
PAGE = ROOT / "frontend/pages/v2-performance.html"
FIXTURE = json.loads((ROOT / "tests/fixtures/season_overview_2384.json").read_text())
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2"}
# sha256 of V3SeasonStrip.render(fixture weeks, default options), taken on origin/sprint/sprint-198 before #2384.
DESKTOP_STRIP_SHA = "241bac86e492fe7c33d41535243ca59b8147e3b77d31a674941210a1528e575a"


def _phone_css():
    return CSS.split("#2384 Season on phones and tablets")[1]


def test_race_detail_stacks_on_phone_and_tablet():  # AC1
    c = _phone_css()
    assert ".v3-race-head { flex-wrap: wrap" in c
    assert ".v3-race-actions { flex: 1 1 100%" in c
    assert "-webkit-line-clamp: 2" in c


def test_races_list_two_lines_with_goal_or_estimate_and_warning_on_second():  # AC2
    assert "v3-rl-m2" in JS
    assert ".v3-rl-m2 { display: block" in _phone_css() and ".v3-rl-meta { display: none" in _phone_css()


def test_load_chart_is_drawn_for_the_width_not_scaled():  # AC3
    assert "o.narrow" in STRIP and "slotPx" in STRIP and "o.px" in STRIP
    assert "narrow: isNarrow()" in JS
    assert "scrollLeft" in JS


def test_timeline_and_gap_chart_use_real_width_with_list_for_unfit_labels():  # AC4
    assert "v3-tl-list" in JS and "isNarrow()" in JS
    assert "narrowG" in JS and ".v3-gap-svg--px text { font-size: 12px; }" in CSS


def test_legend_is_closed_behind_a_button_on_phones():  # AC5
    assert "data-legend-toggle" in JS and ">Legend</button>" in JS


def test_status_pill_one_line():  # AC6
    assert re.search(r"\.v3-applied \{[^}]*white-space: nowrap", CSS)


def test_season_bundle_rebuilt():
    b = (ROOT / "frontend/js/season-bundle.js").read_text()
    assert "data-legend-toggle" in b and "slotPx" in b


# --- real narrow windows ---------------------------------------------------------------
def _serve(route):
    url = route.request.url.replace("http://t.local", "").split("?")[0]
    if url == "/api/v2/season/overview":
        return route.fulfill(content_type="application/json", body=json.dumps(FIXTURE))
    if url.startswith("/api/"):
        return route.fulfill(content_type="application/json", body="{}")
    f = PAGE if url == "/page" else ROOT / "frontend" / url.lstrip("/")
    if f.is_file():
        return route.fulfill(content_type=TYPES.get(f.suffix, "application/octet-stream"), body=f.read_bytes())
    return route.fulfill(status=404, body="")


def _open(p, w, h):
    try:
        b = p.chromium.launch()
    except Exception:
        pytest.skip("chromium not installed")
    pg = b.new_context(viewport={"width": w, "height": h}, is_mobile=w < 641).new_page()
    pg.route("**/*", lambda r: _serve(r) if r.request.url.startswith("http://t.local") else r.abort())
    pg.goto("http://t.local/page")
    pg.wait_for_selector(".v3-rl-row", state="attached", timeout=10000)
    pg.wait_for_timeout(600)
    return b, pg


def test_desktop_chart_is_unchanged():  # AC: pixel for pixel at 1440 -> identical drawing
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        b, pg = _open(p, 1440, 900)
        out = pg.evaluate("""(o)=>V3SeasonStrip.render(o.weeks,{today:o.today,current_week:o.current_week})""", FIXTURE)
        b.close()
    assert hashlib.sha256(out.encode()).hexdigest() == DESKTOP_STRIP_SHA


@pytest.mark.parametrize("w,h", [(390, 844), (430, 932), (768, 1024), (1024, 768), (1280, 800)])
def test_season_page_widths(w, h):  # AC: widths, no sideways scroll, >=12px on screen, readable race
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        b, pg = _open(p, w, h)
        r = pg.evaluate("""()=>{const de=document.documentElement;
          const small=[...document.querySelectorAll('#v3-season-root svg text')].filter(t=>{
            const m=t.getScreenCTM(); const fs=parseFloat(getComputedStyle(t).fontSize)*(m?m.a:1);
            return t.getBoundingClientRect().width>0 && fs<11.95}).map(t=>t.textContent.slice(0,14));
          const vis=s=>[...document.querySelectorAll(s)].filter(e=>e.offsetParent!==null);
          const title=document.querySelector('.v3-race-title'), actions=document.querySelector('.v3-race-actions'),
                meta=document.querySelector('.v3-race-meta'), panel=document.querySelector('.v3-v4-race-panel');
          const tb=title.getBoundingClientRect(), ab=actions.getBoundingClientRect(), mb=meta.getBoundingClientRect(), pb=panel.getBoundingClientRect();
          const lh=parseFloat(getComputedStyle(title).lineHeight)||parseFloat(getComputedStyle(title).fontSize)*1.2;
          const row=document.querySelector('.v3-rl-row'), nm=row.querySelector('.v3-rl-name b'), tss=row.querySelector('.v3-rl-tss'), cons=row.querySelector('.v3-rl-consult');
          const applied=document.querySelector('.v3-applied');
          const lg=document.querySelector('.v3-plan-card .v3-legend');
          return {sw:de.scrollWidth,cw:de.clientWidth,small,
            titleW:tb.width, titleLines:Math.round(tb.height/lh), titleChars:title.textContent.length,
            actionsBelow:ab.top>=mb.bottom-1, actionsW:ab.width, panelW:pb.width, metaBelow:mb.top>=tb.bottom-1,
            rowH:row.getBoundingClientRect().height, nameRight:nm.getBoundingClientRect().right, tssLeft:tss.getBoundingClientRect().left,
            consRight:cons.getBoundingClientRect().right, rowRight:row.getBoundingClientRect().right,
            nameW:nm.getBoundingClientRect().width,
            appliedH:applied?applied.getBoundingClientRect().height:0,
            legendVisible:!!(lg&&lg.offsetParent!==null), legendBtn:vis('[data-legend-toggle]').length,
            tileCols:getComputedStyle(document.querySelector('.v3-kpis')).gridTemplateColumns.split(' ').length,
            chartScrolls:(()=>{const s=document.querySelector('.v3-plan-svg').parentNode;return s.scrollWidth>s.clientWidth+2})(),
            mark:[...document.querySelectorAll('.v3-rl-m2 [data-race-mark]')].filter(e=>e.offsetParent).length}}""")
        b.close()
    assert r["sw"] <= r["cw"], r
    if w < 1280:  # 1280 and up keep the desktop chart untouched (pixel for pixel), as the ticket requires
        assert r["small"] == [], r
    assert r["appliedH"] < 30, r
    if w <= 1024:
        assert r["metaBelow"] and r["actionsBelow"], r
        assert r["actionsW"] >= r["panelW"] - 60, r
        assert r["titleLines"] <= 2 and r["titleW"] >= 150, r
        assert r["tileCols"] == 2, r
        assert r["tssLeft"] > r["nameRight"] - 1 and r["consRight"] <= r["rowRight"] + 1, r
        assert r["nameW"] >= 12 * 7, r
        assert r["rowH"] < 80, r
        assert r["legendBtn"] >= 1 and not r["legendVisible"], r
        assert r["chartScrolls"], r
        assert r["mark"] >= 1, r  # race warning mark shows on line 2
    else:
        assert not r["legendBtn"], r
