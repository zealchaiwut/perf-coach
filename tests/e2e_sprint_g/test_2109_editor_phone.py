"""#2109 Playwright on seeded data: strength editor live sync + invalid JSON, phone Gym logging offline.
Boards: StrengthEditor.dc.html, Android.dc.html. In-process only (see harness.py)."""
import json

import harness as H
from conftest import open_week


def open_editor(page):
    open_week(page)
    page.evaluate("V2SessionEditor.openPlanned({plannedDate:'%s', weekStart:'%s'})" % (H.day(0), H.WS))
    page.wait_for_selector("#v2-se-json", timeout=5000)
    page.wait_for_selector("#se-cards .se-card", timeout=5000)


def card_names(page):
    return page.locator("#se-cards .se-card").all_inner_texts()


# ── editor: live sync ─────────────────────────────────────────────────────────
def test_editor_cards_follow_the_json_live(env):
    page, seed, st, _ = env
    open_editor(page)
    assert len(card_names(page)) == 3
    assert "Back squat" in page.inner_text("#se-cards")
    doc = json.loads(page.input_value("#v2-se-json"))
    doc["sections"][1]["exercises"][0]["name"] = "Front squat"
    page.fill("#v2-se-json", json.dumps(doc, indent=2))
    page.wait_for_function("document.querySelector('#se-cards').innerText.includes('Front squat')", timeout=4000)
    assert "Back squat" not in page.inner_text("#se-cards")
    assert "Valid" in page.inner_text("#se-status")
    assert page.locator("#v2-se-save").is_enabled()
    assert H.real_errors(st) == []


# ── editor: invalid JSON ──────────────────────────────────────────────────────
def test_editor_invalid_json_keeps_last_cards_and_blocks_save(env):
    page, seed, st, _ = env
    open_editor(page)
    good = page.input_value("#v2-se-json")
    before = card_names(page)
    page.fill("#v2-se-json", good[:-12])                 # truncated: not parseable
    page.wait_for_function("document.querySelector('#se-status').innerText.includes('Save is off')", timeout=4000)
    assert "Line" in page.inner_text("#se-status")
    assert page.locator("#v2-se-save").is_disabled()
    assert len(card_names(page)) == len(before)          # last good cards stay
    page.fill("#v2-se-json", good)
    page.wait_for_function("document.querySelector('#se-status').innerText.includes('Valid')", timeout=4000)
    assert page.locator("#v2-se-save").is_enabled()


def test_editor_schema_error_turns_one_card_red_with_a_line(env):
    page, seed, st, _ = env
    open_editor(page)
    doc = json.loads(page.input_value("#v2-se-json"))
    doc["sections"][2]["params"]["rounds"] = 0
    page.fill("#v2-se-json", json.dumps(doc, indent=2))
    page.wait_for_selector("#se-cards .se-card.is-err", timeout=4000)
    assert "Line " in page.inner_text("#se-cards .se-card.is-err")
    assert page.locator("#v2-se-save").is_disabled()


# ── phone: logging offline ────────────────────────────────────────────────────
PHONE_SESSION = {
    "id": "ps-1", "date": H.day(0), "name": "Strength A", "session_type": "strength", "status": "planned", "plan_source": "coach",
    "template_key": "strength-a", "estimated_tss": 30, "version_id": None,
    "exercises": [
        {"name": "Back squat", "section_id": 1, "section_title": "Heavy", "section_format": "straight",
         "sets": [{"reps": 5, "kg": 70}, {"reps": 5, "kg": 70}], "rest_after_seconds": 0},
        {"name": "Calf stretch", "section_id": 2, "section_title": "Cool-down", "section_format": "straight",
         "sets": [{"time_s": 30}], "rest_after_seconds": 0},
    ],
}


def test_phone_gym_logs_sets_offline_and_queues_for_sync(browser, client):
    seed = H.Seed()
    ctx, state = H.make_context(browser, client, seed, width=390, height=844)
    page = ctx.new_page()
    H.watch(page, state)
    state["ignore"] += ["ERR_INTERNET_DISCONNECTED", "Failed to load resource"]
    page.goto(H.ORIGIN + "/m/today")
    page.wait_for_function("window.MStore && window.MSync", timeout=8000)
    # The phone's bundle is already on the device (as after an earlier online visit).
    page.evaluate("b => MStore.setBundle(b, 'etag-1')", {"sessions": [PHONE_SESSION], "week_sessions": [PHONE_SESSION], "today": {}})
    seed.offline_api = True                                 # the server is unreachable from here on
    page.goto(H.ORIGIN + "/m/gym/ps-1")
    page.wait_for_selector(".mg .mg-tick", timeout=8000)
    assert "Back squat" in page.inner_text("#m-main")
    page.locator(".mg-tick").first.click()                  # tick set 1
    page.wait_for_selector(".mg-tick.on", timeout=3000)
    saved = page.evaluate("MStore.getSession()")
    assert any(k.startswith("e0:") for k in saved["results"])   # written to the device, not the server
    assert seed.posts == []
    # finish the session: tick everything, then Done queues one session_log op
    for _ in range(6):
        t = page.locator(".mg-tick:not(.on)")
        if t.count() == 0:
            break
        t.first.click()
        page.wait_for_timeout(150)
    page.evaluate("MGym.persist()")
    outbox_before = page.evaluate("MStore.listOutbox()")
    assert outbox_before == []
    page.evaluate("""() => { const s = window.__s || null; return MStore.getSession().then(x => { x.screen = 'finish'; return MStore.setSession(x); }); }""")
    page.goto(H.ORIGIN + "/m/gym/ps-1")
    page.wait_for_selector("#m-done", timeout=8000)
    page.click("#m-sync-now")
    page.wait_for_function("MStore.listOutbox().then(o => o.length === 1) && true", timeout=3000)
    ops = page.evaluate("MStore.listOutbox()")
    assert len(ops) == 1 and ops[0]["op_type"] == "session_log"
    assert ops[0]["payload"]["session_id"] == "ps-1"
    assert seed.posts == []                                  # still offline: nothing reached the server
    # back online: the queued op is delivered once and the outbox empties
    seed.offline_api = False
    page.evaluate("MSync.flush()")
    page.wait_for_function("MStore.listOutbox().then(o => o.length === 0)", timeout=5000)
    assert len(seed.posts) >= 1 and seed.posts[0]["ops"][0]["op_type"] == "session_log"
    ctx.close()
