"""#2135 / #2349 editor header More never covered; centred discard dialog. In-process Playwright (no live HTTP)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e_sprint_h"))
import harness as H  # noqa: E402
from hseed import open_week  # noqa: E402

HIT = """(sel) => { const b = document.querySelector(sel); const r = b.getBoundingClientRect();
  const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!el && b.contains(el); }"""


def _open(page):
    open_week(page)
    page.evaluate("V2SessionEditor.openPlanned({plannedDate:'%s', weekStart:'%s'})" % (H.day(0), H.WS))
    page.wait_for_selector("#se-cards .se-card", timeout=5000)


def _edit(page):
    page.click('[data-tab="json"]')
    page.fill("#v2-se-json", page.input_value("#v2-se-json").replace('"reps": 10', '"reps": 11', 1) + " ")


def test_escape_with_edits_shows_discard_dialog(env):
    page, _, st, _ = env
    _open(page)
    _edit(page)
    page.keyboard.press("Escape")
    dlg = page.locator(".se-dlg")
    assert dlg.count() == 1 and "Discard your changes?" in dlg.inner_text()
    assert page.locator("#v2-session-editor.is-open").count() == 1
    assert page.evaluate("document.getElementById('v2-session-editor').hasAttribute('inert')")  # behind: no clicks, no focus
    page.keyboard.press("Escape")  # Escape means Keep editing
    assert page.locator(".se-dlg").count() == 0
    assert page.locator("#v2-session-editor.is-open").count() == 1
    assert page.input_value("#v2-se-json").endswith("} ")  # the edit (a trailing space) is kept
    page.keyboard.press("Escape")
    page.click(".se-dlg [data-dlg=yes]")
    page.wait_for_selector("#v2-session-editor:not(.is-open)", state="attached", timeout=3000)
    assert st["dialogs"] == []


def test_no_edits_closes_at_once(env):
    page, *_ = env
    _open(page)
    page.keyboard.press("Escape")
    page.wait_for_selector("#v2-session-editor:not(.is-open)", state="attached", timeout=3000)


@pytest.mark.parametrize("w,h", [(1440, 900), (390, 844)])
def test_more_clickable(env, w, h):
    page, *_ = env
    page.set_viewport_size({"width": w, "height": h})
    _open(page)
    assert page.evaluate(HIT, "#se-more"), "More covered"
    page.click("#se-more")
    assert not page.locator(".se-head .se-menu").first.is_hidden()
