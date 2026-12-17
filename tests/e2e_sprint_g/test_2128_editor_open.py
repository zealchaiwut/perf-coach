"""#2128 Playwright on seeded data: click the real buttons in the session drawer and the editor.
Playwright's click() fails if another element (e.g. the scrim) would receive it. In-process only."""
import time

import harness as H
from conftest import open_week

STR_ROW = {"session_v2": H.STRENGTH_JSON}


def _with_strength(seed):
    seed.items["p-str"] = H.item("p-str", H.day(0), "Light strength", kind="strength", tss=30, duration_min=45)
    seed.dates["p-str"] = H.day(0)
    real = seed.api
    seen = {"ctx": 0, "lib": 0, "rules": 0}

    def api(method, path, query, body):
        if path == "/api/planned-sessions" and method == "GET" and query.get("from", [""])[0] == H.day(0):
            out = real(method, path, query, body)
            for d in out[1]["days"]:
                for r in d["planned"]:
                    if r["id"] == "p-str":
                        r.update(STR_ROW)
            return out
        if path == "/api/plan/revamp-planned-editor/context":
            seen["ctx"] += 1
        if path == "/api/exercises/library":
            seen["lib"] += 1
            return 200, [{"name": "Goblet squat", "groups": ["legs"], "focus_tags": [], "default_sets": 3, "default_reps": "8",
                          "default_load": None, "tss_weight": 1.0, "race_week_safe": True}]
        if path == "/api/plan/rule-evaluate":
            seen["rules"] += 1
            return 200, {"level": "ok", "results": []}
        return real(method, path, query, body)

    seed.api = api
    return seen


def test_drawer_edit_opens_editor_instantly_and_buttons_are_clickable(env):
    page, seed, st, _ = env
    seen = _with_strength(seed)
    open_week(page)
    page.evaluate("V2SessionDrawer.open({plannedId:'p-str', kind:'strength', date:'%s', weekStart:'%s'})" % (H.day(0), H.WS))
    page.wait_for_selector("#v2-drawer.is-open .sd", timeout=5000)
    page.wait_for_function("!document.querySelector('#v2-drawer').innerText.includes('Loading session')", timeout=5000)
    t0 = time.perf_counter()
    page.locator('#v2-drawer [data-sd-act="edit"]').click(timeout=3000)     # fails if the scrim covers it
    page.wait_for_selector("#se-cards .se-card", timeout=3000)
    assert "Back squat" in page.inner_text("#se-cards")
    assert time.perf_counter() - t0 < 0.3, "editor must show its content within 300 ms of Edit"
    page.wait_for_function("true")
    assert seen["lib"] >= 1 and seen["ctx"] >= 1   # library and context load in the background
    # the editor's own buttons are clickable
    page.locator("#se-more").click(timeout=3000)
    page.locator("#se-more").click(timeout=3000)
    page.locator("#v2-se-cancel").click(timeout=3000)
    page.wait_for_selector("#v2-se-json", state="hidden", timeout=3000)
    assert H.real_errors(st) == []
