"""#2135 editor footer never covered; inline discard bar. In-process Playwright (no live HTTP)."""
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
    page.fill("#v2-se-json", page.input_value("#v2-se-json").replace('"reps": 10', '"reps": 11', 1) + " ")


def test_escape_with_edits_shows_discard_bar(env):
    page, _, st, _ = env
    _open(page)
    _edit(page)
    page.keyboard.press("Escape")
    bar = page.locator(".se-foot .v2-inline-confirm")
    assert bar.count() == 1 and "Discard changes?" in bar.inner_text()
    assert page.locator("#v2-session-editor.is-open").count() == 1
    page.click(".v2-inline-confirm [data-ic=no]")
    assert page.locator(".v2-inline-confirm").count() == 0
    page.keyboard.press("Escape")
    page.click(".v2-inline-confirm [data-ic=yes]")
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
    assert not page.locator(".se-foot .se-menu").first.is_hidden()
