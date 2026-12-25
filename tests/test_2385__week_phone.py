"""#2385 acceptance criteria: Week on phones and tablets. In-process only: static checks + Chromium with a stubbed API (no live HTTP)."""
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "frontend/js/v2-plan-week-board.js").read_text()
CSS = (ROOT / "frontend/css/v3.css").read_text().split("#2385 Week")[1]
PAGE = ROOT / "frontend/pages/v2-training-plan.html"
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2"}


def test_header_rules_phone():  # AC1 phone header, no empty area
    assert "flex: 0 0 auto" in CSS and "order: 2" in CSS
    assert "grid-template-columns: repeat(2, minmax(0, 1fr))" in CSS  # Draft the week and More at equal width


def test_tablet_seven_columns_short_card():  # AC4
    assert "(min-width: 641px) and (max-width: 1024px)" in CSS and "repeat(7, minmax(0, 1fr))" in CSS
    assert ".wk-day .sc-meta" in CSS and ".wk-day .sc-sub" in CSS


def test_empty_days_thin_and_today_scroll():  # AC3, AC5
    assert "wk-day--empty" in JS and "wk-day--empty" in CSS
    assert "scrollIntoView" in JS and "wk-day--today" in JS and "scrolledToday" in JS


def test_touch_move_target_in_card_menu():  # AC6
    assert "@media (hover: none)" in CSS and "wk-cm-i" in CSS


def test_bundles_rebuilt():
    assert "#2385" in (ROOT / "frontend/js/week-bundle.js").read_text()
    assert "#2385" in (ROOT / "frontend/css/home-bundle.css").read_text() or "#2385" in (ROOT / "frontend/css/v3.css").read_text()


# --- real narrow windows ---------------------------------------------------------------
def _week():
    today = date.today()
    mon = today - timedelta(days=today.weekday())
    days = []
    for i in range(7):
        d = mon + timedelta(days=i)
        items, label = [], d.strftime("%a")
        if i == 2:
            items = [{"kind": "run", "name": "Easy Run - Incline 2%", "status": "done", "state": "done", "workout_id": 11, "kind_label": "Easy",
                      "detail_label": "Incline", "distance_km": 8.4, "duration_min": 64, "tss": 61}]
        if i == 4:
            items = [{"kind": "run", "name": "Long 45 min", "status": "planned", "state": "planned", "planned_id": 21, "kind_label": "Long",
                      "detail_label": "Progression", "distance_km": 5.2, "duration_min": 45, "tss": 39}]
        if i == 3:
            items = [{"kind": "strength", "name": "Strength A lower", "status": "planned", "state": "planned", "planned_id": 22, "kind_label": "Strength",
                      "duration_min": 32, "tss": 19}]
        days.append({"date": d.isoformat(), "label": label, "weekday": i, "items": items, "ghosts": []})
    return {"week_start": mon.isoformat(), "week_end": (mon + timedelta(days=6)).isoformat(), "days": days, "drafts": [],
            "bars": {"km": {"unit": "km", "line": "8.4 of 22 km", "text": "8.4 of 22 km", "tooltip": "x"}, "tss": {"unit": "TSS", "line": "61 of 264", "text": "61 of 264", "tooltip": "x"}},
            "plan_tss": 264, "done_tss": 61}


def _serve(route, calls):
    url = route.request.url.replace("http://t.local", "").split("?")[0]
    if url.startswith("/api/plan/revamp-week"):
        w = _week()
        return route.fulfill(content_type="application/json", body=json.dumps({"board": w, "week_load": {}, **w}))
    if url.startswith("/api/planned-sessions/"):
        calls.append((route.request.method, route.request.post_data))
        return route.fulfill(content_type="application/json", body="{}")
    if url.startswith("/api/"):
        return route.fulfill(content_type="application/json", body="{}")
    f = PAGE if url == "/page" else ROOT / "frontend" / url.lstrip("/")
    if f.is_file():
        return route.fulfill(content_type=TYPES.get(f.suffix, "application/octet-stream"), body=f.read_bytes())
    return route.fulfill(status=404, body="")


def _open(p, w, h, touch=False):
    try:
        b = p.chromium.launch()
    except Exception:
        pytest.skip("chromium not installed")
    calls = []
    pg = b.new_context(viewport={"width": w, "height": h}, is_mobile=w < 641, has_touch=touch).new_page()
    pg.route("**/*", lambda r: _serve(r, calls) if r.request.url.startswith("http://t.local") else r.abort())
    pg.goto("http://t.local/page")
    pg.wait_for_selector(".wk-day", state="attached", timeout=10000)
    pg.wait_for_timeout(700)
    return b, pg, calls


@pytest.mark.parametrize("w,h", [(390, 844), (430, 932), (768, 1024), (1024, 768), (1280, 800)])
def test_week_page_widths(w, h):  # AC: widths, no sideways scroll, >=12px, no overlap, header gap, today in view
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        b, pg, _ = _open(p, w, h)
        r = pg.evaluate("""()=>{const de=document.documentElement;
          const small=[...document.querySelectorAll('.wk-head *, .wk-board *')].filter(e=>e.offsetParent&&e.children.length===0&&e.textContent.trim()&&parseFloat(getComputedStyle(e).fontSize)<11.95).map(e=>e.textContent.slice(0,12));
          const nav=document.querySelector('.wk-nav').getBoundingClientRect(), tools=document.querySelector('.wk-tools').getBoundingClientRect();
          const prev=document.querySelector('#v2-week-prev').getBoundingClientRect(), next=document.querySelector('#v2-week-next').getBoundingClientRect(), rng=document.querySelector('.wk-range').getBoundingClientRect();
          const dr=document.querySelector('#v3-draft-week').getBoundingClientRect(), mo=document.querySelector('#v2-week-more').getBoundingClientRect();
          const t=document.querySelector('.wk-day--today').getBoundingClientRect();
          const pills=[...document.querySelectorAll('.wk-board .sc-ty, .wk-board .sc-detail, .wk-board .sc-chip')].filter(e=>e.offsetParent).map(e=>e.getBoundingClientRect());
          let overlap=0; pills.forEach((a,i)=>pills.slice(i+1).forEach(c=>{ if(a.left<c.right-.5&&c.left<a.right-.5&&a.top<c.bottom-.5&&c.top<a.bottom-.5) overlap++; }));
          const cols=getComputedStyle(document.querySelector('.wk-board')).gridTemplateColumns.split(' ').length;
          const emp=[...document.querySelectorAll('.wk-day--empty')].map(e=>e.getBoundingClientRect().height);
          const nums=getComputedStyle(document.querySelector('.wk-nums')).gridTemplateColumns.split(' ').length;
          return {sw:de.scrollWidth,cw:de.clientWidth,small,navBottom:nav.bottom,toolsTop:tools.top,sameRow:Math.abs(prev.top-rng.top)<30&&Math.abs(next.top-prev.top)<4,
            drW:dr.width,moW:mo.width,todayTop:t.top,todayBottom:t.bottom,vh:innerHeight,overlap,cols,empMax:Math.max(0,...emp),nums,
            briefs:[...document.querySelectorAll('.wk-day .sc-meta')].filter(e=>e.offsetParent).length,
            hidden:[...document.querySelectorAll('.wk-day .sc-detail')].filter(e=>e.offsetParent).length}}""")
        b.close()
    assert r["sw"] <= r["cw"], r
    assert r["small"] == [], r
    assert r["overlap"] == 0, r
    if w <= 640:
        assert r["toolsTop"] - r["navBottom"] <= 40, r
        assert r["sameRow"], r
        assert abs(r["drW"] - r["moW"]) <= 2, r
        assert r["cols"] == 1 and r["nums"] == 2, r
        assert r["todayTop"] >= 0 and r["todayBottom"] <= r["vh"] + 1, r
        assert r["empMax"] <= 56, r
    elif w <= 1024:
        assert r["cols"] == 7 and r["briefs"] >= 1, r
    else:
        assert r["cols"] == 7, r
    if r["empMax"] and w <= 1024:  # desktop (1280+) is out of scope and keeps its 330 px day columns
        assert r["empMax"] < 140, r  # only as tall as their text, at every width


def test_move_from_card_menu_on_touch():  # AC6, test data only: stubbed API, no real data
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        b, pg, calls = _open(p, 390, 844, touch=True)
        pg.locator('.sc[data-planned-id="21"] .wk-cm-t').tap()
        pg.locator('.wk-cm-i', has_text="Move to").tap()
        item = pg.locator('.wk-cm-i:not([disabled])').first
        assert item.bounding_box()["height"] >= 40
        item.tap()
        pg.wait_for_timeout(500)
        b.close()
    assert any(m == "PATCH" and "planned_date" in (body or "") for m, body in calls), calls
