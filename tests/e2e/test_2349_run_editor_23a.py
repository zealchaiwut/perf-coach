"""#2349 Playwright (in-process, no live HTTP): run editor as board 23a. Test user data only, mocked API."""
import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_2333_session_editor_screenshots as t33  # noqa: E402
from test_plan_settings_drawer_screenshots import browser, client  # noqa: E402,F401

H = t33.H
OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-23/sprint-aa-2349"

LONG = {"schema_version": 2, "kind": "run", "slot": "long", "target_rpe": 3, "sections": [
    {"type": "run_main", "kind": "main", "name": "Easy", "zone": "easy", "params": {"minutes": 71}},
    {"type": "cooldown", "kind": "cooldown", "name": "Cool-down", "zone": "easy", "params": {"minutes": 5}}]}


def kinds(page):
    return [s["kind"] for s in json.loads(page.input_value("#v2-se-json"))["sections"]]


def open_run(browser, client, width=1440, height=1000, v2=None, tab=None):
    seed = t33.Seed()
    ctx, st = H.make_context(browser, client, seed, width=width, height=height)
    page = ctx.new_page()
    H.watch(page, st)
    page.goto(H.ORIGIN + "/v2/training/plan")
    page.wait_for_function("window.V2SessionEditor")
    if tab:
        page.evaluate("t => localStorage.setItem('perf-coach:editor-tab:test-user', t)", tab)
    page.evaluate("([v2]) => window.V2SessionEditor.openPlanned({sessionId: 'p1', plannedDate: '2026-12-26', weekStart: '2026-12-21', "
                  "row: {name: 'Long 86 min', session_type: 'run', session_v2: v2}})", [v2 or copy.deepcopy(LONG)])
    page.wait_for_selector("#v2-se-type")
    page.wait_for_selector(".se-total")
    return ctx, page, seed, st


def test_add_warmup_stay_in_form_drag_save_reopen(browser, client):
    ctx, page, seed, st = open_run(browser, client)
    try:
        assert page.locator('[data-tab="form"].on').count() == 1, "the first time opens Form"
        page.click("#se-add-sec")
        assert [t.split("\n")[0] for t in page.locator("#se-sec-menu button").all_inner_texts()] == ["Warm-up", "Main", "Reps", "Strides", "Cool-down"]
        assert "Arm circles" not in page.inner_text("#se-sec-menu")
        page.click('#se-sec-menu [data-snip="r-warmup"]')
        page.wait_for_selector('#se-form [data-fsi="2"]')
        assert page.locator('[data-tab="form"].on').count() == 1, "adding a section never changes the tab"
        assert page.evaluate("document.activeElement.closest('[data-fsi]').getAttribute('data-fsi')") == "0"  # first field of the new section
        page.evaluate("document.querySelector('[data-tab=json]').click()")
        assert kinds(page) == ["warmup", "main", "cooldown"]
        page.click('[data-tab="form"]')
        # drag the warm-up handle below Main
        h = page.locator('[data-drag="0"]').bounding_box()
        t = page.locator('[data-fsi="1"]').bounding_box()
        page.mouse.move(h["x"] + 6, h["y"] + 6); page.mouse.down()
        page.mouse.move(h["x"] + 6, t["y"] + t["height"] - 4, steps=8)
        assert page.locator(".se-dropline:not([hidden])").count() == 1
        page.mouse.up()
        page.wait_for_function("document.querySelector('#v2-se-json').value.indexOf('\"warmup\"') > document.querySelector('#v2-se-json').value.indexOf('\"run_main\"')")
        assert page.locator('[data-tab="form"].on').count() == 1
        page.click('[data-tab="json"]'); assert kinds(page) == ["main", "warmup", "cooldown"]
        page.click('[data-tab="form"]')
        page.click("#v2-se-save")
        page.wait_for_function("document.getElementById('v2-session-editor').hidden")
        saved = seed.saved[-1]["session_v2"]
        assert [s["kind"] for s in saved["sections"]] == ["main", "warmup", "cooldown"]
        # reopen from what was saved: same order
        ctx2, page2, _, st2 = open_run(browser, client, v2=saved)
        try:
            page2.click('[data-tab="json"]')
            assert kinds(page2) == ["main", "warmup", "cooldown"]
        finally:
            ctx2.close()
        assert H.real_errors(st) == []
    finally:
        ctx.close()


def test_keyboard_reorder_announces_and_remove_has_undo(browser, client):
    ctx, page, seed, st = open_run(browser, client)
    try:
        page.focus('[data-drag="0"]')
        page.keyboard.press("ArrowDown")
        assert "moved to position 2 of 2" in page.inner_text("#se-live")
        assert page.evaluate("document.activeElement.getAttribute('data-drag')") == "1"
        page.click('[data-f-rmsec="0"]')  # acts at once
        assert page.locator("[data-fsi]").count() == 1
        page.click("#se-undo-type")
        assert page.locator("[data-fsi]").count() == 2
    finally:
        ctx.close()


def test_escape_dialog_keeps_edits_and_blocks_the_sheet(browser, client):
    ctx, page, seed, st = open_run(browser, client)
    try:
        page.select_option('[data-f-zone="0"]', "steady")
        page.keyboard.press("Escape")
        assert page.locator(".se-dlg").count() == 1
        assert page.locator(".se-dlg [data-dlg=no]").evaluate("e => e === document.activeElement"), "Keep editing has the focus"
        assert page.evaluate("document.getElementById('v2-session-editor').inert")
        page.keyboard.press("Escape")
        assert page.locator(".se-dlg").count() == 0 and page.locator("#v2-session-editor.is-open").count() == 1
        assert page.input_value('[data-f-zone="0"]') == "steady"
        for opener in ("#v2-se-close", "#v2-se-cancel"):  # ✕ and Cancel use the same dialog
            page.click(opener); assert page.locator(".se-dlg").count() == 1
            page.keyboard.press("Escape")
        page.click("#se-more"); page.click('[data-more="delete"]')
        assert "Delete this session?" in page.inner_text(".se-dlg")
        page.keyboard.press("Escape")
    finally:
        ctx.close()


def test_header_footer_and_single_total(browser, client):
    ctx, page, seed, st = open_run(browser, client)
    try:
        assert [b.strip() for b in page.locator("#v2-se-cancel, #v2-se-save").all_inner_texts()] == ["Cancel", "Save"]
        assert page.locator(".se-foot button").count() == 2
        page.click("#se-more")
        assert [t for t in page.locator("#se-more-menu button").all_inner_texts()] == [
            "Duplicate", "Save as template", "Preview as the phone runs it", "JSON schema", "Format", "Delete"]
        assert page.locator("#se-more-menu .is-danger").inner_text() == "Delete"
        assert page.locator(".se-total").count() == 1 and page.locator(".se-esttot, .se-estrow").count() == 0
        assert page.get_attribute(".se-total", "title")
        assert page.inner_text("#se-status").strip() == ""  # valid shows nothing
        hs = {page.locator(s).evaluate("e => e.getBoundingClientRect().height") for s in (".se-chips .se-chipsel >> nth=0", ".se-est")}
        assert hs == {36.0}
    finally:
        ctx.close()


def test_last_tab_is_remembered_per_user(browser, client):
    ctx, page, seed, st = open_run(browser, client)
    try:
        page.click('[data-tab="json"]')
        page.evaluate("V2SessionEditor.close()")
        page.evaluate("([v2]) => window.V2SessionEditor.openPlanned({sessionId: 'p1', plannedDate: '2026-12-26', weekStart: '2026-12-21', row: {name: 'x', session_type: 'run', session_v2: v2}})", [copy.deepcopy(LONG)])
        page.wait_for_selector("#v2-se-type")
        assert page.evaluate("Object.keys(localStorage).some(k => k.indexOf('perf-coach:editor-tab:') === 0)")
    finally:
        ctx.close()


@pytest.mark.parametrize("w,h", [(1440, 1000), (1024, 900), (390, 844)])
def test_screenshots(browser, client, w, h):
    OUT.mkdir(parents=True, exist_ok=True)
    ctx, page, seed, st = open_run(browser, client, width=w, height=h)
    try:
        page.screenshot(path=str(OUT / f"run-{w}.png"))
        page.click("#se-add-sec"); page.screenshot(path=str(OUT / f"section-menu-{w}.png"))
        page.click('#se-sec-menu [data-snip="r-warmup"]')
        g = page.locator('[data-drag="0"]').bounding_box(); t = page.locator('[data-fsi="2"]').bounding_box()
        page.mouse.move(g["x"] + 6, g["y"] + 6); page.mouse.down(); page.mouse.move(g["x"] + 6, t["y"] + 6, steps=6)
        page.screenshot(path=str(OUT / f"dragging-{w}.png")); page.mouse.up()
        page.keyboard.press("Escape")
        page.wait_for_selector(".se-dlg")
        page.screenshot(path=str(OUT / f"discard-{w}.png"))
        page.keyboard.press("Escape")
    finally:
        ctx.close()
    ctx, page, seed, st = open_run(browser, client, width=w, height=h, v2=t33.STRENGTH)
    try:
        page.screenshot(path=str(OUT / f"strength-{w}.png"))
    finally:
        ctx.close()
