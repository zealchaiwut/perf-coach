"""#2379 keyboard, focus, names and targets. In-process only: pages are read from disk, the browser gets set_content (no HTTP)."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PAGES = sorted((ROOT / "frontend/pages").glob("v2-*.html"))
A11Y = (ROOT / "frontend/js/lib/a11y.js").read_text()
DRAWER_PAGES = {"v2-training-log.html": ["v2-drawer", "v2-session-editor"], "v2-performance.html": ["v2-perf-drawer"]}


def _html(p):
    return p.read_text()


# AC: Headings + main + skip link
@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_one_h1_main_landmark_and_helper_loaded(page):
    h = _html(page)
    assert len(re.findall(r"<h1[ >]", h)) == 1
    assert 'role="main"' in h or "<main" in h
    if page.name != "v2-forbidden.html":
        assert "/js/lib/a11y.js" in h  # skip link + live regions + names come from the one helper


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_no_heading_level_jump(page):
    levels = [int(x) for x in re.findall(r"<h([1-6])[ >]", _html(page))]
    for a, b in zip(levels, levels[1:]):
        assert b <= a + 1, (page.name, levels)


def test_season_cards_use_h2_not_h3():
    for f in ("v3-season.js", "v3-season-readiness.js"):
        assert "<h3" not in (ROOT / "frontend/js" / f).read_text()


# AC: one dialog helper for all drawers and popovers
@pytest.mark.parametrize("f", ["v2-session-drawer.js", "v2-strength-drawer.js", "v2-performance.js", "v2-session-editor.js", "v2-sync-status.js", "v3-season.js"])
def test_every_drawer_uses_the_one_helper(f):
    js = (ROOT / "frontend/js" / f).read_text()
    assert "A11y.open(" in js or "A11y.watch(" in js
    assert "A11y.close(" in js or "A11y.watch(" in js


# AC: touch targets
def test_target_css_24_mouse_44_touch():
    css = (ROOT / "frontend/css/revamp.css").read_text()
    assert "max(100%, 24px)" in css and "max(100%, 44px)" in css and "@media (pointer: coarse)" in css


# AC: charts that need no action do not take focus; focusable groups have names
def test_chart_groups_are_named_or_not_focusable():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:
            pytest.skip("chromium not installed")
        pg = b.new_page()
        pg.set_content('<body><main><svg><g tabindex="0" role="img" data-week="2026-01-05"><title>Week of 5 Jan</title></g><g tabindex="0"><rect/></g></svg>'
                       '<button><svg viewBox="0 0 1 1"><path d="M0 0"/></svg></button></main></body>')
        pg.add_script_tag(content=A11Y)
        pg.wait_for_timeout(200)
        r = pg.evaluate("""()=>({named: document.querySelector('[data-week]').getAttribute('aria-label'),
          unnamedFocusable: document.querySelectorAll('svg [tabindex]:not([aria-label])').length,
          iconHidden: document.querySelector('button svg').getAttribute('aria-hidden'),
          skip: !!document.querySelector('a.a11y-skip[href^="#"]')})""")
        b.close()
    assert r == {"named": "Week of 5 Jan", "unnamedFocusable": 0, "iconHidden": "true", "skip": True}


HARNESS = """<body><button id="opener">Open session</button><div id="other"><a href="#" id="behind">behind</a></div>
<div id="bd" class="rv-drawer-backdrop" hidden></div>
<aside id="dr" role="dialog" aria-modal="true" aria-labelledby="t" hidden><h2 id="t">Session</h2><button id="a">A</button><input id="b" aria-label="B"><button id="c">C</button></aside>
<div id="dlg" role="alertdialog" hidden><button id="y">Discard</button><button id="n">Keep</button></div></body>"""


def _browser():
    sync = pytest.importorskip("playwright.sync_api")
    ctx = sync.sync_playwright().start()
    try:
        b = ctx.chromium.launch()
    except Exception:
        ctx.stop()
        pytest.skip("chromium not installed")
    pg = b.new_page()
    pg.set_content(HARNESS)
    pg.add_script_tag(content=A11Y)
    return ctx, b, pg


# AC: tab order, focus moves in and returns, Escape, page behind unreachable
def test_focus_moves_in_stays_in_returns_and_escape_closes_top_only():
    ctx, b, pg = _browser()
    try:
        pg.evaluate("""()=>{const o=document.getElementById('opener'); o.focus();
          const d=document.getElementById('dr'); d.hidden=false;
          window.__shut=[]; A11y.open(d,{trigger:o,onClose:()=>{window.__shut.push('dr');d.hidden=true;A11y.close(d)}});}""")
        assert pg.evaluate("document.activeElement.id") == "a"  # focus moved in
        order = []
        for _ in range(4):
            pg.keyboard.press("Tab")
            order.append(pg.evaluate("document.activeElement.id"))
        assert order == ["b", "c", "a", "b"]  # tab order wraps inside the drawer
        pg.keyboard.press("Shift+Tab")
        pg.keyboard.press("Shift+Tab")
        pg.keyboard.press("Shift+Tab")
        assert pg.evaluate("document.activeElement.id") == "b"  # a, then wraps back to c, then b
        assert pg.evaluate("document.getElementById('other').hasAttribute('inert')")  # page behind unreachable
        # a second dialog on top: Escape closes only it
        pg.evaluate("""()=>{const x=document.getElementById('dlg'); x.hidden=false;
          A11y.open(x,{trigger:document.activeElement,onClose:()=>{window.__shut.push('dlg');x.hidden=true;A11y.close(x)}});}""")
        assert pg.evaluate("document.activeElement.id") == "y"
        pg.keyboard.press("Escape")
        assert pg.evaluate("window.__shut") == ["dlg"]
        assert pg.evaluate("document.activeElement.id") == "b"  # returned to where it was
        pg.keyboard.press("Escape")
        assert pg.evaluate("window.__shut") == ["dlg", "dr"]
        assert pg.evaluate("document.activeElement.id") == "opener"  # returned to the session
        assert not pg.evaluate("document.getElementById('other').hasAttribute('inert')")
    finally:
        b.close(); ctx.stop()


def test_announce_uses_polite_and_assertive_live_regions():
    ctx, b, pg = _browser()
    try:
        pg.evaluate("A11y.announce('Saved'); A11y.announce('Save failed', {assertive:true})")
        pg.wait_for_timeout(120)
        assert pg.evaluate("document.querySelector('[role=status][aria-live=polite]').textContent") == "Saved"
        assert pg.evaluate("document.querySelector('[role=alert][aria-live=assertive]').textContent") == "Save failed"
    finally:
        b.close(); ctx.stop()


# AC: every control has a name (real page markup, drawers included)
@pytest.mark.parametrize("name", ["v2-training-log.html", "v2-performance.html", "v2-home.html", "v2-settings.html"])
def test_no_unnamed_button_or_field_in_page_markup(name):
    sync = pytest.importorskip("playwright.sync_api")
    h = re.sub(r"<script\b.*?</script>", "", _html(ROOT / "frontend/pages" / name), flags=re.S)
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:
            pytest.skip("chromium not installed")
        pg = b.new_page()
        pg.set_content(h)
        pg.add_script_tag(content=A11Y)
        pg.wait_for_timeout(150)
        bad = pg.evaluate("""()=>[...document.querySelectorAll('button,a[href],input:not([type=hidden]),select,textarea')].filter(e=>{
          const n=(e.getAttribute('aria-label')||e.getAttribute('aria-labelledby')||e.textContent.trim()||e.title||'');
          const l=e.labels&&e.labels.length; return !n&&!l&&!e.closest('[hidden]')}).map(e=>e.outerHTML.slice(0,80))""")
        b.close()
    assert bad == []


# AC: saved / failed / syncing are announced
def test_toasts_are_live_regions_and_failures_are_assertive():
    for page in PAGES:
        h = _html(page)
        if 'id="rv-toast"' in h or 'id="v2-toast"' in h:
            assert re.search(r'id="(rv|v2)-toast"[^>]*role="status"[^>]*aria-live="polite"', h), page.name
    for f in ("revamp-ui.js", "v2-sync-status.js", "v2-toast.js"):
        assert "assertive: true" in (ROOT / "frontend/js" / f).read_text(), f
