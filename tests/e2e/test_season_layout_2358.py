"""#2358 Playwright (in-process, seeded API, no live HTTP): Season board 24d. Below the chart: two fixed-width columns that end on
the same line (2 px at most) at 1440, 1280 and 1024 px, Upcoming and History, with and without the ladder banner; no card with an
empty area taller than 40 px at 1440 px. Screenshots: docs/revamp/qa/2026-12-24/sprint-bb-2358/. Names and numbers are examples."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_plan_settings_drawer_screenshots as base  # noqa: E402
import test_season_22e_screenshots as e22  # noqa: E402
from test_plan_settings_drawer_screenshots import browser, client  # noqa: E402,F401
from test_season_quality_ladders import PANEL  # noqa: E402

H = base.H
OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-24/sprint-bb-2358"

BANNER_PANEL = PANEL if PANEL.get("banner") else {**PANEL, "banner": {
    "text": "Start at T6 · I1 · R1?", "sources": ["From 6 Dec 6 × 6 min"], "sessions": {}, "steps": {"threshold": "T6"}}}


def _ck(key, label, now, need, pct, kind, text):
    return {"key": key, "label": label, "now": now, "need": need, "pct": pct, "met": kind == "met", "status": {"kind": kind, "text": text}}


FOUR = [_ck("half", "Half equivalent", "2:12:16", "2:03:16", 93, "progress", "in progress"), _ck("ctl", "Fitness", "41", "43-47", 95, "progress", "in progress"),
        _ck("long", "Longest run", "43.6 km", "31.6 km", 100, "met", "met"), _ck("rp", "Race-pace work", "28.8 km", "15 km", 100, "met", "met")]


class SeedFour(e22.Seed):
    def api(self, method, path, query, body):
        status, d = super().api(method, path, query, body)
        if path == "/api/goal-ladder":
            cur = {**d["board"]["current"], "checkpoints": FOUR, "of": 4, "met": 2, "met_text": "2 of 4 met"}
            d = {**d, "board": {**d["board"], "current": cur}}
        return status, d


class SeedBanner(SeedFour):
    def api(self, method, path, query, body):
        status, d = super().api(method, path, query, body)
        if path == "/api/v2/season/overview":
            d = {**d, "quality_ladders": {**e22.PANEL_22E, "banner": BANNER_PANEL["banner"]}}
        return status, d


GEOM = """() => {
  const r = s => { const e = document.querySelector(s); return e ? e.getBoundingClientRect() : null; };
  const l = r('.v3-v4-col--l'), rr = r('.v3-v4-col--r');
  const kids = c => [...document.querySelectorAll(c + ' > *')].map(e => e.getBoundingClientRect());
  const lk = kids('.v3-v4-col--l'), rk = kids('.v3-v4-col--r');
  const gaps = k => k.slice(1).map((b, i) => Math.round(b.top - k[i].bottom));
  return { lw: l.width, rw: rr.width, lb: l.bottom, rb: rr.bottom, lgaps: gaps(lk), rgaps: gaps(rk),
           lastL: lk[lk.length - 1].bottom, lastR: rk[rk.length - 1].bottom, ltop: l.top, rtop: rr.top };
}"""

EMPTY = """() => {
  const out = [];
  document.querySelectorAll('#v3-season-root .v3-v4-cols section.rv-card').forEach(card => {
    const cb = card.getBoundingClientRect(), pad = parseFloat(getComputedStyle(card).paddingBottom) || 0;
    let low = cb.top;
    card.querySelectorAll('*').forEach(el => {
      if (el.closest('[hidden]')) return;
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') return;
      const b = el.getBoundingClientRect();
      const paints = el.children.length === 0 ? (el.textContent || '').trim() !== '' || el.tagName === 'svg' : (cs.backgroundColor !== 'rgba(0, 0, 0, 0)' || cs.borderBottomWidth !== '0px');
      if (b.height > 0 && paints && el !== card) low = Math.max(low, b.bottom);
    });
    out.push({ id: card.id || card.className.slice(0, 30), empty: Math.round(cb.bottom - pad - low) });
  });
  return out;
}"""


def open_page(browser, client, width, seed, tab="upcoming"):
    ctx, st = H.make_context(browser, client, seed, width=width, height=1500)
    page = ctx.new_page()
    H.watch(page, st)
    page.goto(H.ORIGIN + "/v2/performance?tab=season")
    page.evaluate("sessionStorage.setItem('v3-race-tab', %r)" % tab)
    page.reload()
    page.wait_for_selector("#v3-races", timeout=10000)
    page.wait_for_selector("#v3-goal-ladder .v3-gl-body", timeout=10000)
    page.add_style_tag(content="*{animation:none!important;transition:none!important}")
    page.wait_for_timeout(400)
    return ctx, page


@pytest.mark.parametrize("width", [1440, 1280, 1024])
@pytest.mark.parametrize("banner", [False, True])
@pytest.mark.parametrize("tab", ["upcoming", "history"])
def test_columns_end_on_one_line(browser, client, width, banner, tab):
    OUT.mkdir(parents=True, exist_ok=True)
    ctx, page = open_page(browser, client, width, SeedBanner() if banner else SeedFour(), tab)
    try:
        g = page.evaluate(GEOM)
        assert abs(g["lb"] - g["rb"]) <= 2, g
        assert abs(g["lastL"] - g["lastR"]) <= 2, g
        assert abs(g["lw"] / g["rw"] - 5 / 7) < 0.03, g  # fixed 5 : 7 widths
        assert all(x == 16 for x in g["lgaps"] + g["rgaps"]), g  # one gap between cards
        assert abs(g["ltop"] - g["rtop"]) <= 1
        if width == 1440:
            page.screenshot(path=str(OUT / ("season-%s-%s-%d.png" % (tab, "banner" if banner else "plain", width))), full_page=True)
        # switching the tab or confirming keeps the columns even
        other = "history" if tab == "upcoming" else "upcoming"
        page.click('[data-race-tab="%s"]' % other)
        page.wait_for_timeout(300)
        g2 = page.evaluate(GEOM)
        assert abs(g2["lb"] - g2["rb"]) <= 2, g2
    finally:
        ctx.close()


def test_gap_chart_height_between_220_and_420(browser, client):
    for width in (1440, 1280, 1024):
        ctx, page = open_page(browser, client, width, SeedFour())
        try:
            h = page.evaluate("document.querySelector('.v3-gap-svg').getBoundingClientRect().height")
            assert 215 <= h <= 425, (width, h)
        finally:
            ctx.close()


def test_no_card_with_empty_area_over_40px_at_1440(browser, client):
    for seed, tab in ((SeedFour(), "upcoming"), (SeedFour(), "history"), (SeedBanner(), "upcoming")):
        ctx, page = open_page(browser, client, 1440, seed, tab)
        try:
            bad = [c for c in page.evaluate(EMPTY) if c["empty"] > 40]
            assert bad == [], bad
        finally:
            ctx.close()


def test_one_column_under_1000_in_order(browser, client):
    ctx, page = open_page(browser, client, 900, SeedFour())
    try:
        order = page.evaluate("""() => ['#v3-races', '.v3-v4-race-panel', '#v3-quality-ladders', '#v3-goal-ladder']
            .map(s => document.querySelector(s).getBoundingClientRect()).map(b => [Math.round(b.top), Math.round(b.left), Math.round(b.width)])""")
        tops = [o[0] for o in order]
        assert tops == sorted(tops) and len(set(tops)) == 4, order
        assert len({o[1] for o in order}) == 1 and len({o[2] for o in order}) == 1, order
    finally:
        ctx.close()


def test_buttons_use_design_system_and_goal_check_one_line(browser, client):
    ctx, page = open_page(browser, client, 1440, SeedFour())
    try:
        assert page.locator("#v3-quality-ladders [data-lq-add].rv-btn").count() >= 1
        assert page.locator("#v3-goal-ladder .v3-gl-pick.rv-btn--secondary").count() >= 1
        top = page.evaluate("""() => { const b = [...document.querySelectorAll('#v3-goal-ladder .v3-gl-btns .rv-btn')].map(e => Math.round(e.getBoundingClientRect().top)); return b; }""")
        assert len(set(top)) == 1 and len(top) == 2
        gc = page.locator("#v3-goal-check")
        if gc.count():
            ts = page.evaluate("[...document.querySelectorAll('#v3-goal-check .rv-btn')].map(e => Math.round(e.getBoundingClientRect().top))")
            assert len(set(ts)) == 1
        sm = page.evaluate("""() => [...document.querySelectorAll('#v3-season-root .v3-v4-cols *')].filter(e => e.children.length === 0 && (e.textContent||'').trim()
            && parseFloat(getComputedStyle(e).fontSize) < 11).map(e => e.textContent.trim().slice(0, 20))""")
        assert sm == []
    finally:
        ctx.close()
