"""#2127 one z-index scale; drawer above scrim and clickable. Static contract + in-process Playwright click-through."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = ROOT / "frontend" / "css"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e_sprint_h"))


def _rule(css, selector_re):
    return [m.group(0) for m in re.finditer(selector_re + r"[^{]*\{[^}]*\}", css)]


def test_scale_tokens_defined():
    css = (CSS / "revamp.css").read_text()
    for k, v in (("scrim", 60), ("sheet", 70), ("menu", 80), ("toast", 90)):
        assert re.search(r"--z-%s:\s*%d;" % (k, v), css), k


def test_scrim_below_drawer_in_css():
    css = (CSS / "revamp.css").read_text()
    assert "z-index: var(--z-scrim)" in "".join(_rule(css, r"body\.rv-page \.rv-drawer-backdrop"))
    assert "z-index: var(--z-sheet)" in "".join(_rule(css, r"body\.rv-page \.rv-drawer"))
    assert "z-index: 65" not in (CSS / "session-editor.css").read_text()


def test_no_conflicting_hardcoded_overlay_z_index():
    css = (CSS / "revamp.css").read_text()
    # the overlay classes touched by #2127 no longer carry literal values
    for sel in ("rv-sync-backdrop", "rv-sync-panel", "rv-popover-backdrop", "rv-modal-backdrop", "rv-confirm-backdrop", "rv-race-modal-backdrop", "rv-tag-menu"):
        blocks = _rule(css, r"\." + sel + r"\b")
        assert blocks and all(not re.search(r"z-index:\s*\d", b) for b in blocks), sel
    assert "style.zIndex" not in (ROOT / "frontend/js/v2-session-editor.js").read_text()


def test_drawer_click_through(env):
    import pytest
    pytest.importorskip("playwright")
    from hseed import open_week
    page, seed, st, _ = env
    open_week(page)
    page.locator(".sc[data-sc-state]").first.click(position={"x": 12, "y": 12})
    page.wait_for_selector("#v2-drawer.is-open .sd", timeout=5000)
    ok = page.evaluate("""() => {
      const d = document.querySelector('#v2-drawer'); const r = d.getBoundingClientRect();
      const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      return !!el && d.contains(el);
    }""")
    assert ok, "drawer covered by scrim"
    # scrim click closes
    page.evaluate("document.querySelector('#v2-drawer-backdrop').click()")
    page.wait_for_selector("#v2-drawer:not(.is-open)", state="attached", timeout=3000)
