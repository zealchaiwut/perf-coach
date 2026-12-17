"""#2129 Playwright click-through: real clicks in the + Exercise picker, JSON and Form tabs. In-process only (seeded)."""
import harness as H
from conftest import open_week

LIB = [
    {"name": "Arm swings", "groups": ["warmup"], "focus_tags": ["upper"], "default_sets": 2, "default_reps": "15", "default_load": None, "tss_weight": 1.0, "race_week_safe": True},
    {"name": "Glute bridge", "groups": ["warmup"], "focus_tags": ["lower"], "default_sets": 2, "default_reps": "12", "default_load": None, "tss_weight": 1.0, "race_week_safe": True},
    {"name": "Bent row", "groups": ["superset"], "focus_tags": ["upper"], "default_sets": 3, "default_reps": "10", "default_load": "30 kg", "tss_weight": 1.0, "race_week_safe": True},
    {"name": "Hip thrust", "groups": ["accessories"], "focus_tags": ["lower"], "default_sets": 4, "default_reps": "10", "default_load": "40 kg", "tss_weight": 1.0, "race_week_safe": True},
    {"name": "Plank", "groups": ["isometric"], "focus_tags": ["core"], "default_sets": 3, "default_reps": "30 s", "default_load": None, "tss_weight": 1.0, "race_week_safe": True},
    {"name": "Back squat", "groups": ["heavy_compound"], "focus_tags": ["lower"], "default_sets": 5, "default_reps": "5", "default_load": "70 kg", "tss_weight": 1.0, "race_week_safe": False},
]


def _seed(seed):
    seed.items["p-str"] = H.item("p-str", H.day(0), "Light strength lower", kind="strength", tss=30, duration_min=45)
    seed.dates["p-str"] = H.day(0)
    real = seed.api

    def api(method, path, query, body):
        if path == "/api/planned-sessions" and method == "GET" and query.get("from", [""])[0] == H.day(0):
            out = real(method, path, query, body)
            for d in out[1]["days"]:
                for r in d["planned"]:
                    if r["id"] == "p-str":
                        r["session_v2"] = H.STRENGTH_JSON
            return out
        if path == "/api/exercises/library":
            return 200, LIB
        if path == "/api/plan/revamp-planned-editor/context":
            st, body_ = real(method, path, query, body)
            return st, dict(body_, library=LIB, pattern_focus="lower", name="Light strength")
        return real(method, path, query, body)

    seed.api = api


def _open_editor(page):
    open_week(page)
    page.evaluate("V2SessionDrawer.open({plannedId:'p-str', kind:'strength', date:'%s', weekStart:'%s'})" % (H.day(0), H.WS))
    page.wait_for_selector("#v2-drawer.is-open .sd", timeout=5000)
    page.wait_for_function("!document.querySelector('#v2-drawer').innerText.includes('Loading session')", timeout=5000)
    page.locator('#v2-drawer [data-sd-act="edit"]').click(timeout=3000)
    page.wait_for_selector("#se-cards .se-card", timeout=3000)
    page.wait_for_function("window.V2SessionEditor && document.querySelector('#se-add-ex')")
    page.wait_for_timeout(300)


def _groups(page):
    return page.eval_on_selector_all("#se-pk-list .se-pk-h", "els => els.map(e => e.textContent)")


def _names(page):
    return page.eval_on_selector_all("#se-pk-list .se-pk-n", "els => els.map(e => e.textContent)")


def test_json_tab_warmup_and_superset_suggestions_and_insert(env):
    page, seed, st, _ = env
    _seed(seed)
    _open_editor(page)
    # cursor in the Warm-up section (first card jumps the caret there)
    page.locator('#se-cards .se-card[data-si="0"]').click()
    page.locator("#se-add-ex").click(timeout=3000)
    page.wait_for_selector("#se-picker:not([hidden]) .se-pk-item", timeout=3000)
    assert _groups(page)[0] == "Suggested for Warm-up"
    names = _names(page)
    assert names[:2] == ["Glute bridge", "Arm swings"]            # lower focus (pattern) ranks first
    assert page.locator("#se-pk-list .se-pk-d").first.inner_text() == "2 × 12"
    assert "Hip thrust" not in names[:2] and "Bent row" not in names[:2]
    page.locator("#se-pk-list .se-pk-item", has_text="Glute bridge").click()
    assert '"Glute bridge"' in page.input_value("#v2-se-json")
    # Superset section: superset + accessories first
    page.locator('#se-cards .se-card[data-si="2"]').click()
    page.locator("#se-add-ex").click(timeout=3000)
    page.wait_for_selector("#se-picker:not([hidden]) .se-pk-item", timeout=3000)
    assert _groups(page)[0] == "Suggested for Superset A"
    sup = _names(page)
    assert sup[:2] == ["Hip thrust", "Bent row"]
    assert page.locator("#se-pk-list .se-pk-d").first.inner_text() == "4 × 10 @ 40 kg"
    page.locator("#se-pk-list .se-pk-item", has_text="Bent row").click()
    import json
    obj = json.loads(page.input_value("#v2-se-json"))
    ex = obj["sections"][2]["exercises"][-1]
    assert ex["name"] == "Bent row" and len(ex["sets"]) == 3 and ex["sets"][0] == {"reps": 10, "kg": 30}
    labels = page.eval_on_selector_all('#se-cards .se-card[data-si="2"] .sd-row-l, #se-cards .se-card[data-si="2"] [class*="label"]', "els => els.map(e => e.textContent.trim())")
    txt = page.inner_text('#se-cards .se-card[data-si="2"]')
    for lab in ("A1", "A2", "A3"):
        assert lab in txt, (lab, txt)
    # a second superset (from + Section) and an interval section are lettered B1/B2 by the cards
    import json as _j
    obj["sections"].append({"type": "superset", "name": "Superset B", "params": {"rounds": 3}, "exercises": [
        {"name": "Bent row", "sets": [{"reps": 10}]}, {"name": "Hip thrust", "sets": [{"reps": 10}]}]})
    obj["sections"].append({"type": "interval", "name": "Intervals", "params": {"rounds": 4}, "exercises": [
        {"name": "Plank", "sets": [{"time_s": 30}]}, {"name": "Plank", "sets": [{"time_s": 30}]}]})
    page.fill("#v2-se-json", _j.dumps(obj))
    page.wait_for_selector('#se-cards .se-card[data-si="3"]', timeout=3000)
    sb = page.inner_text('#se-cards .se-card[data-si="3"]')
    assert "B1" in sb and "B2" in sb, sb
    si_ = page.inner_text('#se-cards .se-card[data-si="4"]')
    assert "C1" in si_ and "C2" in si_, si_
    assert H.real_errors(st) == []


def test_form_tab_picker_and_autocomplete(env):
    page, seed, st, _ = env
    _seed(seed)
    _open_editor(page)
    page.locator('[data-tab="form"]').click()
    page.wait_for_selector('[data-f-add="0"]', timeout=3000)
    page.locator('[data-f-add="0"]').click()
    page.wait_for_selector("#se-picker:not([hidden]) .se-pk-item", timeout=3000)
    assert _groups(page)[0] == "Suggested for Warm-up"
    assert _names(page)[0] == "Glute bridge"
    page.locator("#se-pk-list .se-pk-item", has_text="Arm swings").click()
    page.wait_for_selector('[data-f-ex="0:1"]', timeout=3000)
    assert page.input_value('[data-f-ex="0:1"]') == "Arm swings"
    # Superset + Exercise in Form tab
    page.locator('[data-f-add="2"]').click()
    page.wait_for_selector("#se-picker:not([hidden]) .se-pk-item", timeout=3000)
    assert _names(page)[:2] == ["Hip thrust", "Bent row"]
    page.locator("#se-pk-list .se-pk-item", has_text="Hip thrust").click()
    page.locator('[data-tab="json"]').click()
    import json
    ex = json.loads(page.input_value("#v2-se-json"))["sections"][2]["exercises"][-1]
    assert ex["name"] == "Hip thrust" and len(ex["sets"]) == 4 and ex["sets"][0] == {"reps": 10, "kg": 40}
    # keyboard: Escape closes
    page.locator('[data-tab="form"]').click()
    page.locator('[data-f-add="2"]').click()
    page.wait_for_selector("#se-picker:not([hidden])", timeout=3000)
    page.keyboard.press("Escape")
    assert page.locator("#se-picker").is_hidden()
    assert H.real_errors(st) == []
