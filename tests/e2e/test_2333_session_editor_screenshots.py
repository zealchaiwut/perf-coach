"""#2333 Playwright (in-process, no live HTTP): session editor type switch + full preview, board 22b, run and strength.
The mocked API answers from the real backend owners (session_type, session_cards), so the page shows real text."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_plan_settings_drawer_screenshots as base  # noqa: E402
from test_plan_settings_drawer_screenshots import browser, client  # noqa: E402,F401

from backend.services import session_cards, session_type  # noqa: E402
from backend.services.session_schema import validate_and_derive  # noqa: E402

H = base.H
OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-23/sprint-z-2333"
CTX = {"thresholds": {"cp": {"value": 297}, "threshold_pace": {"value": 360}}, "zones": None, "goal_pace": None}
LADDER = {"threshold": {"step": "T1"}, "intervals": {"step": "I1"}}

TEMPO = {"schema_version": 2, "kind": "run", "slot": "threshold", "variant": "tempo", "ladder_step": "T1", "why": "T1 20 min tempo",
         "target_rpe": 6, "sections": [
             {"type": "warmup", "kind": "warmup", "name": "Warm-up", "zone": "easy", "params": {"minutes": 10}},
             {"type": "run_main", "kind": "main", "name": "Tempo", "zone": "tempo", "params": {"minutes": 20}},
             {"type": "cooldown", "kind": "cooldown", "name": "Cool-down", "zone": "easy", "params": {"minutes": 10}}]}
STRENGTH = {"schema_version": 2, "kind": "strength", "slot": "strength", "variant": "A_lower", "sections": [
    {"type": "straight", "name": "Main", "params": {"minutes": 45, "rest_s": 120}, "exercises": [
        {"name": "Back squat", "hint": "last 70 kg × 6", "sets": [{"reps": 5, "rpe": 7.5}] * 3},
        {"name": "Romanian deadlift", "sets": [{"reps": 6, "rpe": 7.5}] * 3},
        {"name": "Plank", "sets": [{"time_s": 40}] * 3}]}]}


class Seed(base.S):
    def __init__(self):
        super().__init__()
        self.saved = []

    def api(self, method, path, query, body):
        if path == "/api/sessions/validate":
            v2 = json.loads(json.loads(body)["text"])
            res = validate_and_derive(v2, threshold_pace_s_per_km=360, ftp_w=297)
            if res.get("ok"):
                from backend.services import run_derive
                res["derived"] = run_derive.derive_session(v2, CTX)
                res["preview"] = session_cards.preview(v2, res["derived"], res.get("duration_minutes"), res.get("tss"))
            return 200, res
        if path == "/api/sessions/change-type":
            b = json.loads(body)
            return 200, session_type.change_type(b["session"], b.get("name"), b["new_type"], ladder_state=LADDER, ctx=CTX)
        if path == "/api/sessions/types":
            return 200, {"groups": session_type.type_options()}
        if path.startswith("/api/planned-sessions/") and method == "PATCH":
            self.saved.append(json.loads(body))
            return 200, {}
        if path.startswith("/api/plan/revamp-planned-editor/context"):
            return 200, {"rules": None, "library": []}
        if path == "/api/exercises/library":
            return 200, []
        return super().api(method, path, query, body)


def open_editor(browser, client, v2, name):
    seed = Seed()
    ctx, st = H.make_context(browser, client, seed, width=1440, height=1000)
    page = ctx.new_page()
    H.watch(page, st)
    page.goto(H.ORIGIN + "/v2/training/plan")
    page.wait_for_function("window.V2SessionEditor")
    page.evaluate("([v2, name]) => window.V2SessionEditor.openPlanned({sessionId: 'p1', plannedDate: '2026-12-23', weekStart: '2026-12-21', "
                  "row: {name: name, session_type: v2.kind, session_v2: v2}})", [v2, name])
    page.wait_for_selector("#v2-se-type")
    page.wait_for_selector(".se-total")
    return ctx, page, seed, st


def test_run_type_switch_updates_everything_and_saves(browser, client):
    ctx, page, seed, st = open_editor(browser, client, TEMPO, "20 min tempo")
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        page.select_option("#v2-se-type", "easy")
        page.wait_for_selector(".se-notice")
        assert "from Tempo T1 to Easy" in page.inner_text(".se-notice")
        assert page.input_value("#v2-se-name").startswith("Easy")
        assert page.inner_text("#se-type-lbl").startswith("Easy")
        assert '"slot": "easy"' in page.input_value("#v2-se-json")
        page.wait_for_function("document.querySelector('.se-total') && document.querySelector('.se-total').textContent.includes('40 min')")
        page.screenshot(path=str(OUT / "editor-run.png"))
        page.click("#v2-se-save")
        page.wait_for_function("document.getElementById('v2-session-editor').hidden")
        body = seed.saved[-1]
        assert body["session_v2"]["slot"] == "easy" and body["session_v2"]["target_rpe"] == 3
        assert body["name"].startswith("Easy")
        assert H.real_errors(st) == []
    finally:
        ctx.close()


def test_undo_and_cancel_change_nothing(browser, client):
    ctx, page, seed, st = open_editor(browser, client, TEMPO, "20 min tempo")
    try:
        before = page.input_value("#v2-se-json")
        page.select_option("#v2-se-type", "recovery")
        page.wait_for_selector(".se-notice")
        page.click("#se-undo-type")
        page.wait_for_function("!document.querySelector('.se-notice') || !document.querySelector('.se-notice').textContent")
        assert page.input_value("#v2-se-json") == before
        page.select_option("#v2-se-type", "long")
        page.wait_for_selector(".se-notice")
        page.click("#v2-se-cancel")
        assert page.locator(".se-dlg").count() == 1  # asks first (#2349 centred dialog)
        assert seed.saved == []
    finally:
        ctx.close()


def test_strength_preview_rows_and_sets_3_to_4(browser, client):
    ctx, page, seed, st = open_editor(browser, client, STRENGTH, "Strength A")
    try:
        rows = page.locator(".se-card .sd-ex")
        assert rows.nth(0).inner_text().replace("\n", " ").count("3 × 5 @ RPE 7.5") == 1
        assert "last 70 kg × 6" in rows.nth(0).inner_text()
        assert "3 × 40 s" in rows.nth(2).inner_text()
        assert "9 sets" in page.inner_text(".se-total")
        page.click('[data-tab="form"]')
        page.fill('[data-f-sets="0:0"]', "4")
        page.locator('[data-f-sets="0:0"]').dispatch_event("change")
        page.wait_for_function("document.querySelector('.se-total').textContent.includes('10 sets')")
        assert "4 × 5 @ RPE 7.5" in page.locator(".se-card .sd-ex").nth(0).inner_text()
        assert "is-hl" in page.locator(".se-card .sd-ex").nth(0).get_attribute("class")
        OUT.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(OUT / "editor-strength.png"))
        assert H.real_errors(st) == []
    finally:
        ctx.close()
