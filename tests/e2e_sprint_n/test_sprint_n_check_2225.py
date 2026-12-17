"""#2225 Sprint N check: one value, every screen. In-process (TestClient serves pages, /api/* seeded): no live HTTP.
The same figure is seeded once and must render identically on every screen that shows it; the run on UAT data
is an owner check at sign-off. Fails on dialogs, console errors, text under 11 px, or any cross-screen mismatch.
Screenshots go to docs/revamp/qa/<date>/sprint-n/."""
import datetime as dt
import importlib.util
import re
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "e2e_sprint_g"))
import harness as H  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


D = _load("e2e_n_draft_2214", TESTS / "e2e" / "test_draft_session_drawer.py")
OUT = H.ROOT / "docs" / "revamp" / "qa" / dt.date.today().isoformat() / "sprint-n"
SIZES = ((1440, 1100), (390, 844))
SMALL = """() => { const out = [], w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
  while ((n = w.nextNode())) { const t = n.nodeValue.trim(); const el = n.parentElement; if (!t || !el) continue;
    if (el.closest('[hidden],script,style,noscript,textarea,option')) continue;
    const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
    if (parseFloat(cs.fontSize) < 11) out.push(el.className + ' "' + t.slice(0, 30) + '"'); }
  return out; }"""
DRAFT_TSS = 29          # one owner value: Easy 35 min
WEEK_TARGET = 114       # one owner value: the race week target, Week header == race card
ISO_DATE = re.compile(r"\b20\d\d-\d\d-\d\d\b")
DOT_ZERO = re.compile(r"\d\.0\s*TSS")
BARE_TSS = re.compile(r"\bTSS[ \t]*\d")
RAW_DURATION = re.compile(r"\b\d{1,2}:\d\d\b(?!\s*(?:/km|h))")


class NSeed(D.DraftSeed):
    def api(self, method, path, query, body):
        st, d = super().api(method, path, query, body)
        if st != 200:
            return st, d
        if path == "/api/plan/revamp-week":
            d["board"]["drafts"][0].update(tss=DRAFT_TSS, estimated_tss=DRAFT_TSS, tss_label="%d TSS" % DRAFT_TSS)
            d["week_load"] = dict(d["week_load"], target_tss=WEEK_TARGET)
        if path == "/api/home/revamp":
            for g in d["your_days"]["groups"]:
                for it in g.get("items", []) + [i for dd in g.get("days", []) for i in dd["items"]]:
                    it.update(tss=DRAFT_TSS, estimated_tss=DRAFT_TSS, tss_label="%d TSS" % DRAFT_TSS)
            for day in d["week_strip"]["days"]:
                for s in day["sessions"]:
                    s["tss"] = DRAFT_TSS
            d["week_strip"]["target_tss"] = WEEK_TARGET
        if path == "/api/training/month":
            for w in d["weeks"]:
                for day in w["days"]:
                    for it in day["items"]:
                        it.update(tss=DRAFT_TSS, estimated_tss=DRAFT_TSS, tss_label="%d TSS" % DRAFT_TSS)
        return st, d


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:
            pytest.skip("chromium not installed: %s" % exc)
        yield b
        b.close()


@pytest.fixture(scope="module")
def client():
    return H.authed_client()


def open_page(browser, client, url, ready, w, h, seed=None):
    seed = seed or NSeed()
    ctx, st = H.make_context(browser, client, seed, width=w, height=h)
    page = ctx.new_page()
    H.watch(page, st)
    st["dialogs"] = []
    page.on("dialog", lambda d: (st["dialogs"].append(d.type), d.dismiss()))
    page.goto(H.ORIGIN + url)
    page.wait_for_selector(ready, timeout=8000)
    page.wait_for_timeout(1200)
    return ctx, page, st


def clean(page, st):
    assert st["dialogs"] == [], st["dialogs"]
    assert H.real_errors(st) == [], H.real_errors(st)
    assert page.evaluate(SMALL) == []  # no text under 11 px


def formats_ok(text):
    assert not ISO_DATE.search(text), ISO_DATE.search(text).group(0)
    assert not DOT_ZERO.search(text), DOT_ZERO.search(text).group(0)
    assert not BARE_TSS.search(text), BARE_TSS.search(text).group(0)


SCREENS = {
    "home": ("/v2/home", "#your-days"),
    "week": ("/v2/training/plan", '.sc[data-sc-state="draft"]'),
    "log": ("/v2/training/log?month=2026-12", '.sc[data-planned-id="%s"]' % D.DRAFT_ID),
}


@pytest.mark.parametrize("width,height", SIZES)
@pytest.mark.parametrize("screen", sorted(SCREENS))
def test_screen_clean_and_formats(browser, client, screen, width, height):
    url, ready = SCREENS[screen]
    ctx, page, st = open_page(browser, client, url, ready, width, height)
    clean(page, st)
    formats_ok(page.inner_text("body"))
    OUT.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(OUT / ("%s-%d.png" % (screen, width))), full_page=True)
    ctx.close()


def draft_tss_texts(page, selector):
    txt = page.inner_text(selector)
    return set(re.findall(r"(\d+(?:\.\d+)?)\s*TSS", txt))


def test_draft_tss_equal_across_screens(browser, client):
    """The draft's TSS reads the same number on Week, Home (Your days + week strip) and the Log calendar."""
    seen = {}
    for screen, sel in (("week", '.sc[data-planned-id="%s"]' % D.DRAFT_ID), ("log", '.sc[data-planned-id="%s"]' % D.DRAFT_ID),
                        ("home", '#your-days [data-draft="%s"]' % D.DRAFT_ID)):
        url, ready = SCREENS[screen]
        ctx, page, st = open_page(browser, client, url, ready, 1440, 1100)
        seen[screen] = draft_tss_texts(page, sel)
        ctx.close()
    assert all(v == {str(DRAFT_TSS)} for v in seen.values()), seen


def test_week_target_equal_week_header_and_home_strip(browser, client):
    ctx, page, st = open_page(browser, client, "/v2/training/plan", ".wk-nav-t", 1440, 1100)
    week = re.sub(r"\s+", " ", page.inner_text("body"))
    ctx.close()
    ctx, page, st = open_page(browser, client, "/v2/home", "#week", 1440, 1100)
    home = re.sub(r"\s+", " ", page.inner_text("#week"))
    ctx.close()
    assert str(WEEK_TARGET) in week, week[:400]
    assert "%d" % WEEK_TARGET in home, home


def test_your_days_lists_a_session_once(browser, client):
    ctx, page, st = open_page(browser, client, "/v2/home", "#your-days", 1440, 1100)
    txt = page.inner_text("#your-days")
    assert txt.count(D.DRAFT_NAME) == 1 or page.locator('#your-days [data-draft="%s"]' % D.DRAFT_ID).count() == 1, txt
    ctx.close()


@pytest.mark.parametrize("screen", sorted(SCREENS))
def test_real_buttons_open_drawer_without_dialogs(browser, client, screen):
    """Click the draft's real card on each screen: the shared drawer opens, no dialog, no console error."""
    url, ready = SCREENS[screen]
    ctx, page, st = open_page(browser, client, url, ready, 1440, 1100)
    sel = '#your-days [data-draft="%s"]' % D.DRAFT_ID if screen == "home" else '.sc[data-planned-id="%s"]' % D.DRAFT_ID
    page.locator(sel).first.click(position={"x": 30, "y": 20}) if screen != "home" else page.locator(sel).first.click()
    page.wait_for_selector("#v2-drawer.is-open .sd", timeout=6000)
    page.wait_for_function("!document.querySelector('#v2-drawer').innerText.includes('Loading session')", timeout=6000)
    assert "Could not load" not in page.inner_text("#v2-drawer")
    assert st["dialogs"] == [] and H.real_errors(st) == []
    ctx.close()
