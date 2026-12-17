"""#2109 every Sprint G mock against its page at 1440 and 390 px, saved to docs/revamp/qa/<date>/sprint-g/.
Fails on console errors, text under 11 px, US or ISO dates, raw keys, and Loading… after 3 s."""
import datetime as dt
import json
import re

import pytest

import harness as H

ROOT = H.ROOT
OUT = ROOT / "docs" / "revamp" / "qa" / dt.date.today().isoformat() / "sprint-g"
MOCKS = ROOT / "docs" / "revamp" / "mocks" / "v3"
WIDTHS = (1440, 390)

ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
US = re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b")
RAW = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)+\b")

# Visible-text probe: every text node's computed size, and the visible text itself.
PROBE = """() => {
  const small = [], seen = new Set();
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n; let text = [];
  while ((n = w.nextNode())) {
    const t = n.nodeValue.trim(); if (!t) continue;
    const el = n.parentElement; if (!el) continue;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || el.closest('[hidden]') || el.closest('script,style,noscript,textarea,option')) continue;
    const r = el.getBoundingClientRect(); if (r.width === 0 || r.height === 0) continue;
    text.push(t);
    const px = parseFloat(cs.fontSize);
    if (px < 11) { const k = el.tagName + '.' + el.className + ':' + px; if (!seen.has(k)) { seen.add(k); small.push(k + ' "' + t.slice(0, 30) + '"'); } }
  }
  return { small, text: text.join('\\n') };
}"""


def screens():
    def week(page, seed):
        page.goto(H.ORIGIN + "/v2/training/plan")
        page.wait_for_selector(".sc[data-sc-state]", timeout=8000)

    def drawer(sel):
        def go(page, seed):
            week(page, seed)
            page.locator(sel).first.click(position={"x": 12, "y": 12})
            page.wait_for_selector("#v2-drawer.is-open .sd", timeout=5000)
            page.wait_for_function("!document.querySelector('#v2-drawer').innerText.includes('Loading session')", timeout=5000)
        return go

    def editor(page, seed):
        week(page, seed)
        page.evaluate("V2SessionEditor.openPlanned({plannedDate:'%s', weekStart:'%s'})" % (H.day(0), H.WS))
        page.wait_for_selector("#se-cards .se-card", timeout=5000)

    def log(page, seed):
        page.goto(H.ORIGIN + "/v2/training/log")
        page.wait_for_timeout(1200)

    return [
        ("week", "TrainingWeek.dc.html", week),
        ("drawer-moved", "WeekScenarios.dc.html", drawer('.sc[data-sc-state="done"][data-planned-id="p-moved"]')),
        ("drawer-partial", "WeekScenarios.dc.html", drawer('.sc[data-sc-state="partial"]')),
        ("drawer-missed", "WeekScenarios.dc.html", drawer('.sc[data-sc-state="missed"]')),
        ("strength-editor", "StrengthEditor.dc.html", editor),
        ("log", "TrainingLog.dc.html", log),
    ]


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("name,mock,go", screens(), ids=[s[0] for s in screens()])
def test_screen_rules_and_screenshot(browser, client, name, mock, go, width):
    seed = H.Seed()
    height = 844 if width == 390 else 1100
    ctx, state = H.make_context(browser, client, seed, width=width, height=height)
    page = ctx.new_page()
    H.watch(page, state)
    go(page, seed)
    page.wait_for_timeout(3200)                              # the 3 s Loading… rule needs 3 s to pass
    OUT.mkdir(parents=True, exist_ok=True)
    live = OUT / ("%s-page-%d.png" % (name, width))
    page.screenshot(path=str(live), full_page=False)
    probe = page.evaluate(PROBE)
    # mock beside the page, same width
    mpage = ctx.new_page()
    mpage.route("**/*", lambda r: r.abort() if not r.request.url.startswith("file:") else r.continue_())
    mpage.goto((MOCKS / mock).as_uri(), wait_until="domcontentloaded")
    mpage.wait_for_timeout(600)
    mock_png = OUT / ("%s-mock-%d.png" % (name, width))
    mpage.screenshot(path=str(mock_png), full_page=False)
    try:
        from PIL import Image
        a, b = Image.open(mock_png), Image.open(live)
        canvas = Image.new("RGB", (a.width + b.width, max(a.height, b.height)), (255, 255, 255))
        canvas.paste(a, (0, 0)); canvas.paste(b, (a.width, 0))
        canvas.save(OUT / ("%s-%d.png" % (name, width)))
    except ImportError:
        pass
    text = probe["text"]
    problems = []
    if H.real_errors(state):
        problems.append("console: %s" % H.real_errors(state)[:3])
    if probe["small"]:
        problems.append("text under 11px: %s" % probe["small"][:5])
    for rx, label in ((ISO, "ISO date"), (US, "US date"), (RAW, "raw key")):
        m = rx.search(text)
        if m:
            problems.append("%s: %r" % (label, m.group(0)))
    if re.search(r"Loading…|Loading\.\.\.", text):
        problems.append("Loading… still visible after 3 s")
    ctx.close()
    assert not problems, "%s@%d: %s" % (name, width, "; ".join(problems))
