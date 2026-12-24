"""#2358 Playwright (in-process, seeded API, no live HTTP): Home row Daily check-in | Fitness signal | Load balance has equal heights
and no card has an empty area taller than 40 px at 1440 px. Test data only. Screenshot: docs/revamp/qa/2026-12-24/sprint-bb-2358/."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_2356_checkin_card_24a as k  # noqa: E402
from test_2356_checkin_card_24a import browser, client, open_home  # noqa: E402,F401

OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-24/sprint-bb-2358"

EMPTY = """(id) => {
  // largest vertical stretch inside the card that no text, svg or painted box covers (bands of painted leaf boxes, merged)
  const card = document.getElementById(id), cb = card.getBoundingClientRect();
  const pad = parseFloat(getComputedStyle(card).paddingBottom) || 0, top = cb.top + (parseFloat(getComputedStyle(card).paddingTop) || 0);
  const bands = [];
  card.querySelectorAll('*').forEach(el => {
    const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden') return;
    const b = el.getBoundingClientRect(); if (!b.height || !b.width) return;
    const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim() !== '');
    const leaf = el.children.length === 0 || el.tagName.toLowerCase() === 'svg' || own;
    const boxed = cs.backgroundColor !== 'rgba(0, 0, 0, 0)' || cs.borderTopWidth !== '0px' || cs.borderBottomWidth !== '0px';
    const paints = leaf ? (own || (el.textContent || '').trim() !== '' || el.tagName.toLowerCase() === 'svg' || boxed) : boxed;
    if (!paints || (!leaf && b.height > 200)) return;
    if (el.tagName.toLowerCase() === 'svg' && el.classList.contains('h4-radar')) { bands.push([b.top, b.bottom, 'radar']); return; }
    bands.push([b.top, b.bottom, el.tagName + '.' + String(el.className.baseVal !== undefined ? el.className.baseVal : el.className).slice(0, 24)]);
  });
  bands.sort((x, y) => x[0] - y[0]);
  let cur = top, worst = 0, at = '';
  bands.forEach(([t, bt, n]) => { if (t - cur > worst) { worst = t - cur; at = n; } cur = Math.max(cur, bt); });
  worst = Math.max(worst, cb.bottom - pad - cur);
  return { h: Math.round(cb.height), empty: Math.round(worst), before: at };
}"""


AXES = [{"label": n, "now": v, "last": v - 3, "focus": n == "Economy", "moved": "+4" if n == "Speed" else None}
        for n, v in (("Endurance", 71), ("Speed", 64), ("Economy", 48), ("Strength", 55), ("Recovery", 80))]
SLOW = {"signal": {"axes": AXES, "focus": {"label": "Economy", "score": 48, "advice": "Add one strides session this week."}, "moved": [{"label": "Speed", "delta": "+4"}], "no_data": []},
        "load": {"ratio_label": "0.97", "seg": {"low": 30, "safe_to": 70}, "marker_pct": 52, "scale": ["Fresh", "Balanced", "Strained"],
                 "trend": [30, 34, 33, 38, 40, 39, 41, 40], "runs_label": "5 runs · 42 km", "advice": "Keep the easy days easy."},
        "trend": {"bars": [], "ladder": []}, "anchors": {"first": None, "others": []}, "results": {"rows": [], "next": None}}


class SeedSlow(k.Seed):
    def api(self, method, path, query, body):
        if path == "/api/home/revamp" and query and "slow" in str(query):
            return 200, {"lower_cards": SLOW}
        return super().api(method, path, query, body)


def test_row_equal_heights_and_filled(browser, client):
    OUT.mkdir(parents=True, exist_ok=True)
    ctx, page, st = open_home(browser, client, SeedSlow("Hold"), 1440)
    try:
        page.wait_for_function("!document.querySelector('#signal .h4-skel, #load .h4-skel')", timeout=8000)
        page.add_style_tag(content='*{transition:none!important}')
        page.wait_for_timeout(1200)
        page.set_viewport_size({"width": 1440, "height": 1700})
        page.locator("#checkin").scroll_into_view_if_needed()
        box = page.evaluate("(() => { const a = document.getElementById('checkin').getBoundingClientRect(), c = document.getElementById('load').getBoundingClientRect(); return {x: a.left, y: a.top + scrollY, width: c.right - a.left, height: a.height}; })()")
        page.screenshot(path=str(OUT / "home-row-1440.png"), full_page=True, clip=box)
        hs = {i: page.evaluate(EMPTY, i) for i in ("checkin", "signal", "load")}
        assert max(v["h"] for v in hs.values()) - min(v["h"] for v in hs.values()) <= 1, hs
        clipped = page.evaluate("""() => { const c = document.querySelector('#signal').getBoundingClientRect();
            return [...document.querySelectorAll('#signal svg.h4-radar text')].filter(t => { const b = t.getBoundingClientRect(); return b.left < c.left + 4 || b.right > c.right - 4; }).map(t => t.textContent); }""")
        assert clipped == [], clipped  # radar labels stay inside the card
        for i, v in hs.items():
            assert v["empty"] <= 40, (i, hs)
    finally:
        ctx.close()
