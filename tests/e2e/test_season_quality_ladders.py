"""#2283 Playwright (in-process): Performance › Season shows the new Quality ladders panel and the
Season & load plan card renders pixel-identically with and without it (chart unchanged)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_plan_settings_drawer_screenshots as base  # noqa: E402
from test_plan_settings_drawer_screenshots import browser, client  # noqa: E402,F401

H = base.H
OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-21/sprint-t-2283"
STEPS = lambda ids, cur: [{"id": i, "label": i, "detail": {"id": i, "title": "Step " + i, "minutes": 55, "km": 9.5, "words": "Step %s at 4:10–4:20/km" % i, "lines": ["Warm-up · 5:30/km", "Cool-down · 5:30/km"]}, "short": "2×12′", "status": "done" if n < cur else ("current" if n == cur else ("next" if n == cur + 1 else "later"))}
                          for n, i in enumerate(ids)]
_X = {"decision_chip": {"symbol": "…", "text": "waiting for phase", "kind": "wait"}, "next_planned": None,
      "not_planned_reason": "Not in the plan this week", "description": "One line about the ladder."}
PANEL = {"banner": {"text": "We suggest T3 · I3 · R1 from your last 8 weeks", "sources": [], "steps": {"threshold": "T3", "intervals": "I3", "race_pace": "R1"},
                    "sessions": {"intervals": [{"date": "2026-12-16", "name": "Intervals", "reps": "8 × 2 min"}]}},
         "rules": "Step up: ≥ 80% reps on target and RPE ≤ plan.", "ladders": [
    {**_X, "title": "Threshold", "slot": "threshold", "current": "T3", "next": "T4", "source": "suggested", "now_text": "T3 · Step T3 at 4:10–4:20/km", "next_text": "T4 · Step T4", "steps": STEPS(["T1", "T2", "T3", "T4", "T5", "T6", "T7"], 2),
     "last": None},
    {**_X, "title": "Intervals", "slot": "intervals", "current": "I3", "next": "I4", "source": "auto", "now_text": "I3 · Step I3 at 4:10–4:20/km", "next_text": "I4 · Step I4", "steps": STEPS(["I1", "I2", "I3", "I4", "I5", "I6"], 2),
     "last": {"step": "I2", "date_label": "Wed 16 Dec", "name": None, "reps_on_target": 7, "reps_total": 8, "rpe": 8,
              "planned_rpe": 8, "rpe_vs_plan": "=", "outcome": "stepped up", "decision": "step up", "execution_pct": 88}},
    {**_X, "title": "Race pace", "slot": "race_pace", "current": "R1", "next": "R2", "source": "suggested", "now_text": "R1 · Step R1 at 4:10–4:20/km", "next_text": "R2 · Step R2", "steps": STEPS(["R1", "R2", "R3", "R4"], 0), "last": None}]}


class Seed(base.S):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    def api(self, method, path, query, body):
        status, data = super().api(method, path, query, body)
        if path == "/api/v2/season/overview" and self.panel:
            data = {**data, "quality_ladders": PANEL}
        return status, data


def shoot(browser, client, panel):
    ctx, st = H.make_context(browser, client, Seed(panel), width=1440, height=1200)
    page = ctx.new_page()
    H.watch(page, st)
    try:
        page.goto(H.ORIGIN + "/v2/performance?tab=season")
        page.wait_for_selector(".v3-plan-card", timeout=10000)
        page.add_style_tag(content="*{animation:none!important;transition:none!important}"
                           "html,body{background:#1f3d8c!important}")  # gradient scales with page height; pin it
        png = page.locator(".v3-plan-card").screenshot()
        if panel:
            page.wait_for_selector("#v3-quality-ladders", timeout=10000)
            OUT.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(OUT / "season-1440.png"), full_page=True)
            text = page.locator("#v3-quality-ladders").inner_text()
            cur = page.locator("#v3-quality-ladders .v3-ql-step.current i").all_inner_texts()
        else:
            text, cur = "", []
        return png, text, cur
    finally:
        ctx.close()


DIFF = """async ([a, b]) => {
  const load = s => new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = 'data:image/png;base64,' + s; });
  const [x, y] = [await load(a), await load(b)];
  if (x.width !== y.width || x.height !== y.height) return 255;
  const px = i => { const c = document.createElement('canvas'); c.width = i.width; c.height = i.height;
    const g = c.getContext('2d'); g.drawImage(i, 0, 0); return g.getImageData(0, 0, i.width, i.height).data; };
  const [p, q] = [px(x), px(y)]; let m = 0;
  for (let k = 0; k < p.length; k++) m = Math.max(m, Math.abs(p[k] - q[k]));
  return m;
}"""


def max_channel_diff(browser, a, b):
    import base64
    page = browser.new_page()
    try:
        return page.evaluate(DIFF, [base64.b64encode(a).decode(), base64.b64encode(b).decode()])
    finally:
        page.close()


def test_panel_shown_and_chart_unchanged(browser, client):
    with_png, text, cur = shoot(browser, client, True)
    without_png, _, _ = shoot(browser, client, False)
    assert cur == ["T3", "I3", "R1"]
    for s in ("Threshold", "Intervals", "Race pace", "NOW · I3", "Step I3 at 4:10", "Not in the plan this week", "I2 · Wed 16 Dec", "7/8 reps on target", "RPE 8 vs plan 8",
              "waiting for phase", "from Intervals · 2026-12-16 · 8 × 2 min", "Confirm all", "Adjust", "How steps move"):
        assert s in text
    # chart region: identical size and no channel differs by more than 2/255 (raster noise only)
    assert max_channel_diff(browser, with_png, without_png) <= 2
