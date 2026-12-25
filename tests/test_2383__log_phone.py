"""#2383 acceptance criteria: Log on phone/tablet. In-process only: static source checks + Chromium with a stubbed API (no live HTTP)."""
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "frontend/js/v2-training-log.js").read_text()
TB = (ROOT / "frontend/js/lib/v2-sync-toolbar.js").read_text()
CSS = (ROOT / "frontend/css/revamp.css").read_text().split("#2383 Log")[1]


def test_phone_month_is_seven_columns_with_dots_and_race_mark():  # AC1
    assert "rv-mini-grid" in JS and "rv-mini-dot" in JS and "rv-mini-race" in JS
    assert "repeat(7, minmax(0, 1fr))" in CSS.split("@media")[0]
    assert "kinds.slice(0, 3)" in JS


def test_phone_month_closed_shows_current_week_only():  # AC1
    assert "miniOpen: false" in JS and 'data-open="0"] .rv-mini-day:not(.is-cur)' in CSS


def test_tap_day_scrolls_to_that_day_in_list():  # AC1
    assert "function jumpToDay" in JS and "scrollIntoView" in JS and 'data-day="' in JS


def test_list_is_main_content_and_nav_single_row():  # AC2, AC3
    assert "flex-wrap: nowrap; justify-content: space-between" in CSS
    assert "rv-list-search-btn" in JS and ".rv-list-filter-chips { flex: 1 1 auto; min-width: 0; flex-wrap: nowrap; overflow-x: auto" in CSS


def test_strength_button_short_label():  # AC4
    assert "rv-btn rv-btn--primary" in TB and "Log strength" in TB and "Log a strength session" in TB


def test_tablet_short_card_and_week_total_under_week():  # AC5
    assert "(min-width: 641px) and (max-width: 1024px)" in CSS
    assert "grid-column: 1 / -1" in CSS and "sc-brief" in JS or "brief" in JS
    assert "rv-month-head--week { display: none; }" in CSS


def test_dots_have_text_and_shape_not_only_colour():  # AC6
    assert "aria-label=\"' + esc(spoken)" in JS and "no sessions" in JS
    assert "rv-mini-dot--support" in CSS and "border-radius: 2px" in CSS


def test_bundles_rebuilt():
    assert "jumpToDay" in (ROOT / "frontend/js/log-bundle.js").read_text()
    assert "#2383" in (ROOT / "frontend/css/home-bundle.css").read_text()


# --- real narrow windows ---------------------------------------------------------------
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}


def _month():
    today = date.today()
    mon = today - timedelta(days=today.weekday())
    first = today.replace(day=1)
    start = first - timedelta(days=first.weekday())
    weeks = []
    for w in range(6):
        days = []
        for i in range(7):
            d = start + timedelta(days=7 * w + i)
            items = []
            if d <= today and d.weekday() in (1, 3, 5):
                items = [{"kind": "run", "name": "Easy run", "status": "done", "state": "done", "workout_id": 100 + d.toordinal() % 1000,
                          "kind_label": "Easy", "distance_km": 8.4, "duration_min": 50, "tss": 60}]
            if d.weekday() == 3:
                items.append({"kind": "strength", "name": "Strength A", "status": "done", "state": "done", "workout_id": 5000 + d.toordinal() % 1000,
                              "kind_label": "Strength", "duration_min": 30})
            if d.weekday() == 6 and d.month == today.month:
                items.append({"kind": "race", "name": "Half", "status": "planned", "race_id": 1, "kind_label": "Race"})
            days.append({"date": d.isoformat(), "in_month": d.month == today.month, "is_today": d == today, "items": items, "ghosts": []})
        weeks.append({"week_start": days[0]["date"], "days": days, "rollup": {"tss_total": 200, "distance_km": 30}, "target_meta": {}})
    return {"month": today.strftime("%Y-%m"), "weeks": weeks, "summary": {"tss_total": 100, "distance_km": 10, "session_count": 4}}


def _serve(route, page):
    url = route.request.url.replace("http://t.local", "").split("?")[0]
    if url.startswith("/api/training/month"):
        return route.fulfill(content_type="application/json", body=json.dumps(_month()))
    if url.startswith("/api/"):
        return route.fulfill(content_type="application/json", body="{}" if "log" not in url else json.dumps({"entries": [], "rollups": []}))
    f = page if url == "/page" else ROOT / "frontend" / url.lstrip("/")
    if f.is_file():
        return route.fulfill(content_type=TYPES.get(f.suffix, "application/octet-stream"), body=f.read_bytes())
    return route.fulfill(status=404, body="")


@pytest.mark.parametrize("w,h", [(390, 844), (430, 932), (768, 1024), (1024, 768), (1280, 800)])
def test_log_page_widths(w, h):  # AC: no sideways scroll, no overlaps, >=12px, mini vs grid
    sync = pytest.importorskip("playwright.sync_api")
    page = ROOT / "frontend/pages/v2-training-log.html"
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:
            pytest.skip("chromium not installed")
        pg = b.new_context(viewport={"width": w, "height": h}, is_mobile=w < 641).new_page()
        pg.route("**/*", lambda r: _serve(r, page) if r.request.url.startswith("http://t.local") else r.abort())
        pg.goto("http://t.local/v2/training/log#x" if False else "http://t.local/page")
        pg.click("#v2-view-switch [data-view=month]")  # #2388: List is the first view; Month is one tap away
        pg.wait_for_selector("#v2-month-body .rv-month-grid", state="attached", timeout=8000)
        r = pg.evaluate("""()=>{const de=document.documentElement;
          const vis=s=>[...document.querySelectorAll(s)].filter(e=>e.offsetParent!==null&&e.getBoundingClientRect().width>0);
          const small=[...document.querySelectorAll('#v2-month-body *')].filter(e=>e.offsetParent&&e.children.length===0&&e.textContent.trim()&&parseFloat(getComputedStyle(e).fontSize)<12).length;
          return {sw:de.scrollWidth,cw:de.clientWidth,mini:vis('.rv-mini-day').length,grid:vis('.rv-month-grid').length,small}}""")
        assert r["sw"] <= r["cw"], r
        assert r["small"] == 0, r
        if w <= 640:
            assert r["grid"] == 0 and r["mini"] == 7, r
            pg.click(".rv-mini-day.is-cur >> nth=0")  # one tap on a day; no overlap among visible mini days
            boxes = pg.evaluate("[...document.querySelectorAll('.rv-mini-day')].filter(e=>e.offsetParent).map(e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]})")
            for i, a in enumerate(boxes):
                for c in boxes[i + 1:]:
                    assert a[2] <= c[0] + 0.5 or c[2] <= a[0] + 0.5 or a[3] <= c[1] + 0.5 or c[3] <= a[1] + 0.5, (a, c)
        else:
            assert r["mini"] == 0 and r["grid"] == 1, r
        b.close()
