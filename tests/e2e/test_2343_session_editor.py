"""#2343 Playwright (in-process, no live HTTP): edit, save, reopen; a forced 500 keeps its red message."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_2333_session_editor_screenshots as t33  # noqa: E402
from test_plan_settings_drawer_screenshots import browser, client  # noqa: E402,F401

from backend.services import session_type  # noqa: E402

H = t33.H


class Seed(t33.Seed):
    fail = False

    def api(self, method, path, query, body):
        if path == "/api/sessions/reclassify":
            b = json.loads(body)
            return 200, session_type.reclassify(b["session"], b.get("name"), b["before"], ladder_state=t33.LADDER, ctx=t33.CTX)
        if path.startswith("/api/planned-sessions/") and method == "PATCH" and self.fail:
            return 500, {"detail": "boom"}
        return super().api(method, path, query, body)


def open_editor(browser, client, v2, name):
    t33.Seed, orig = Seed, t33.Seed
    try:
        return t33.open_editor(browser, client, v2, name)
    finally:
        t33.Seed = orig


def test_zone_change_retypes_before_save_and_save_sends_subtype(browser, client):
    ctx, page, seed, st = open_editor(browser, client, t33.TEMPO, "20 min tempo")
    try:
        page.click('[data-tab="form"]')
        page.select_option('[data-f-zone="1"]', "easy")
        page.wait_for_selector(".se-notice")
        assert "Easy" in page.inner_text(".se-notice")
        assert page.inner_text("#se-type-lbl").startswith("Easy")
        assert page.input_value("#v2-se-name").startswith("Easy")
        assert "target_tss" not in page.input_value("#v2-se-json")
        page.click("#se-undo-type")  # Undo restores the tempo session
        assert '"zone": "tempo"' in page.input_value("#v2-se-json")
        page.select_option('[data-f-zone="1"]', "easy")
        page.wait_for_selector(".se-notice")
        page.click("#v2-se-save")
        page.wait_for_function("document.getElementById('v2-session-editor').hidden")
        assert seed.saved[-1]["session_v2"]["slot"] == "easy"
        assert H.real_errors(st) == []
    finally:
        ctx.close()


def test_forced_500_keeps_red_alert_until_next_edit(browser, client):
    ctx, page, seed, st = open_editor(browser, client, t33.TEMPO, "20 min tempo")
    try:
        # the harness answers from `seed`; make this one fail
        page.evaluate("""() => { const f = window.fetch; window.fetch = (u, o) =>
            (o && o.method === 'PATCH') ? Promise.resolve(new Response(JSON.stringify({detail: 'boom'}), {status: 500, headers: {'Content-Type': 'application/json'}})) : f(u, o); }""")
        page.click("#v2-se-save")
        page.wait_for_selector(".ds-alert--red")
        assert "Something went wrong" in page.inner_text(".ds-alert--red")
        page.wait_for_timeout(600)  # the validation that doFormat started has answered by now
        assert page.locator(".ds-alert--red").count() == 1
        assert page.inner_text("#v2-se-save") == "Save"
        page.fill("#v2-se-name", "x")
        page.click('[data-tab="json"]')
        page.fill("#v2-se-json", page.input_value("#v2-se-json").replace("20", "25", 1))
        page.wait_for_function("!document.querySelector('.ds-alert--red')")
    finally:
        ctx.close()
