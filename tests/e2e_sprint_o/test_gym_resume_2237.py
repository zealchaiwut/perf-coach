"""#2237 Gym session survives app close: reload at points, resume sheet, finish early, discard. In-process harness, no live HTTP."""
import json
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "e2e_sprint_g"))
import harness as H  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")

BUNDLE = {"sessions": [{"id": "s1", "name": "Light strength", "date": "2026-12-14", "version_id": 1, "exercises": [
    {"name": "Arm circles", "section_id": 1, "section_title": "Warm-up", "section_format": "straight", "sets": [{"reps": 15}]},
    {"name": "Split squat", "section_id": 2, "section_title": "Superset A", "section_format": "superset", "pair_label": "A1", "section_rounds": 3, "rest_after_seconds": 90, "sets": [{"reps": 8, "kg": 16}]},
    {"name": "Calf raise", "section_id": 2, "section_title": "Superset A", "section_format": "superset", "pair_label": "A2", "section_rounds": 3, "sets": [{"reps": 12, "kg": 40}]},
]}]}


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:
            pytest.skip("chromium not installed: %s" % exc)
        yield b
        b.close()


@pytest.fixture
def phone(browser):
    client = H.authed_client()

    class Seed:
        offline_api = True

        def api(self, *a):
            return 200, {}

    ctx, state = H.make_context(browser, client, Seed(), 390, 844)
    page = ctx.new_page()
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.type), d.dismiss()))
    page.goto(H.ORIGIN + "/m/today")
    page.evaluate("""async (b) => { await MStore.setBundle(b, 'e1'); }""", BUNDLE)
    yield page, dialogs
    ctx.close()


def _outbox(page):
    return page.evaluate("MStore.listOutbox()")


def test_reload_after_each_tick_keeps_every_tick_and_shows_exact_position(phone):
    page, dialogs = phone
    page.goto(H.ORIGIN + "/m/gym/s1")
    page.click("#mg-start-btn")                          # #2363: Gym opens on a Start step
    page.wait_for_selector("[data-check]")
    page.click("[data-check='0']")                       # tick warm-up
    page.wait_for_selector(".mg-ex")                     # now in the superset
    page.click("[data-tick='1:0']")                      # A1 round 1
    page.wait_for_function("MStore.getSession().then(s => Object.keys(s.results).length === 2)")
    for _ in range(3):                                   # kill and reopen at random points
        page.goto(H.ORIGIN + "/m/gym")
        page.wait_for_selector("#mg-resume")
        assert page.inner_text("#mg-r-sets") == "2"
        assert "Calf raise" in page.inner_text("#mg-r-where")
    st = page.evaluate("MStore.getSession()")
    assert st["position"] == {"section": 1, "round": 0, "exercise": 1, "set": 0}
    assert st["source"]["kind"] == "planned" and st["started_at"]
    page.click("#mg-r-resume")
    page.wait_for_selector(".mg-ex")
    assert dialogs == []


def test_resume_offered_from_another_tab(phone):
    page, _ = phone
    page.goto(H.ORIGIN + "/m/gym/s1")
    page.click("#mg-start-btn")                          # #2363: Gym opens on a Start step
    page.wait_for_selector("[data-check]")
    page.click("[data-check='0']")
    page.wait_for_function("MStore.getSession().then(s => Object.keys(s.results).length === 1)")
    page.goto(H.ORIGIN + "/m/today")
    page.wait_for_selector("#m-resume-bar")             # #2363: a one-line bar, not the resume screen
    assert page.query_selector("#mg-resume") is None
    assert "in progress" in page.inner_text("#m-resume-bar")


def test_finish_early_matches_normal_log_for_sets_done(phone):
    page, _ = phone
    page.goto(H.ORIGIN + "/m/gym/s1")
    page.click("#mg-start-btn")                          # #2363: Gym opens on a Start step
    page.wait_for_selector("[data-check]")
    page.click("[data-check='0']")
    page.wait_for_function("MStore.getSession().then(s => Object.keys(s.results).length === 1)")
    page.goto(H.ORIGIN + "/m/gym")
    page.wait_for_selector("#mg-resume")
    page.click("#mg-r-finish")
    page.wait_for_url("**/m/today")
    page.wait_for_function("MStore.listOutbox().then(o => o.length === 1)")
    op = _outbox(page)[0]
    assert op["op_type"] == "session_log"
    ex = op["payload"]["exercises"]
    assert ex[0]["sets"][0]["done_reps"] == 15 and "done_at" in ex[0]["sets"][0]
    assert "done_reps" not in ex[1]["sets"][0]
    expected = page.evaluate("(r) => MGymSession.loggedExercises(r.s, r.res)", {"s": BUNDLE["sessions"][0], "res": page.evaluate("MStore.getSession().then(s => s.results)")})
    assert json.dumps(ex, sort_keys=True) == json.dumps(expected, sort_keys=True)
    page.goto(H.ORIGIN + "/m/gym")
    assert page.query_selector("#mg-resume") is None


def test_discard_is_inline_two_step_and_clears_the_session(phone):
    page, dialogs = phone
    page.goto(H.ORIGIN + "/m/gym/s1")
    page.click("#mg-start-btn")                          # #2363: Gym opens on a Start step
    page.wait_for_selector("[data-check]")
    page.click("[data-check='0']")
    page.wait_for_function("MStore.getSession().then(s => Object.keys(s.results).length === 1)")
    page.goto(H.ORIGIN + "/m/gym")
    page.wait_for_selector("#mg-resume")
    page.click("#mg-r-discard")
    page.wait_for_selector("#mg-r-discard-yes")
    assert page.evaluate("MStore.getSession().then(s => !!s)")
    page.click("#mg-r-discard-yes")
    page.wait_for_function("MStore.getSession().then(s => !s)")
    assert dialogs == []


def test_timers_correct_after_five_minutes_in_background(phone):
    page, _ = phone
    page.goto(H.ORIGIN + "/m/gym/s1")
    page.click("#mg-start-btn")                          # #2363: Gym opens on a Start step
    page.wait_for_selector("[data-check]")
    page.click("[data-check='0']")
    page.wait_for_selector("[data-tick='1:0']")
    page.click("[data-tick='1:0']")
    page.click("[data-tick='2:0']")
    page.wait_for_function("MStore.getSession().then(s => s.rest_until)")
    t0 = page.evaluate("MStore.getSession().then(s => s.rest_until - s.saved_at)")
    assert 85000 <= t0 <= 91000
    page.goto(H.ORIGIN + "/m/gym")
    page.wait_for_selector("#mg-resume")
    page.clock.fast_forward(5 * 60 * 1000)
    assert page.evaluate("MStore.getSession().then(s => MGymResume.restRemainingMs(s, Date.now()))") == 0
    page.click("#mg-r-resume")
    page.wait_for_selector(".mg-ex")
    assert page.query_selector("#mg-rest-t") is None     # rest elapsed while away


def test_start_step_writes_nothing_until_start_2363(phone):
    page, _ = phone
    page.goto(H.ORIGIN + "/m/gym/s1")
    page.wait_for_selector("#mg-start-btn")
    assert "Light strength" in page.inner_text("#mg-start")
    assert page.evaluate("MStore.getSession().then(s => !s)")
    page.goto(H.ORIGIN + "/m/today")
    page.wait_for_selector("#m-main *")
    assert page.evaluate("MStore.getSession().then(s => !s)")
    assert page.query_selector("#m-resume-bar") is None


def test_finish_early_disabled_with_zero_sets_2363(phone):
    page, _ = phone
    page.goto(H.ORIGIN + "/m/gym/s1")
    page.click("#mg-start-btn")
    page.wait_for_selector("[data-check]")
    page.goto(H.ORIGIN + "/m/gym")
    page.wait_for_selector("#mg-resume")
    assert page.is_disabled("#mg-r-finish")
    assert page.query_selector("#mg-r-why") is not None
    assert not page.is_disabled("#mg-r-discard")


V2_BUNDLE = {"sessions": [{"id": "p1", "name": "Strength A", "date": "2026-12-24", "estimated_tss": 41, "session_v2": {"schema_version": 2, "kind": "strength", "sections": [
    {"type": "straight", "name": "Main", "params": {"rest_s": 0}, "exercises": [
        {"name": "Back squat", "sets": [{"reps": 5, "kg": 70}] * 3},
        {"name": "Romanian deadlift", "sets": [{"reps": 6, "kg": 60}] * 3},
        {"name": "Plank", "sets": [{"time_s": 40}] * 3}]}]}}]}


def test_v2_start_tick_all_finish_queues_log_2363(phone, tmp_path):
    page, _ = phone
    page.evaluate("""async (b) => { await MStore.setBundle(b, 'e2'); }""", V2_BUNDLE)
    page.goto(H.ORIGIN + "/m/gym/p1")
    page.wait_for_selector("#mg-start-btn")
    assert "Strength A" in page.inner_text("#mg-start") and "9 sets" in page.inner_text("#mg-start")
    page.screenshot(path="/tmp/2363-start.png")
    assert page.evaluate("MStore.getSession().then(s => !s)")
    page.click("#mg-start-btn")
    page.wait_for_selector("[data-tick]")
    page.screenshot(path="/tmp/2363-set.png")
    for _ in range(9):
        page.click(".mg-tick:not(.on)")
        page.wait_for_timeout(80)
    page.wait_for_selector("#m-done")
    assert not page.is_disabled("#m-done")
    page.screenshot(path="/tmp/2363-finish.png")
    page.click("#m-done")
    page.wait_for_url("**/m/today")
    page.wait_for_function("MStore.listOutbox().then(o => o.length === 1)")
    ex = _outbox(page)[0]["payload"]["exercises"]
    assert [len(e["sets"]) for e in ex] == [3, 3, 3]
    assert ex[0]["sets"][0]["done_reps"] == 5 and ex[0]["sets"][0]["done_kg"] == 70
    assert ex[2]["sets"][0]["done_time_s"] == 40
