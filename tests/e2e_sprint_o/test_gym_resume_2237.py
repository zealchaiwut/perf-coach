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
    page.wait_for_selector("[data-check]")
    page.click("[data-check='0']")
    page.wait_for_function("MStore.getSession().then(s => Object.keys(s.results).length === 1)")
    page.goto(H.ORIGIN + "/m/today")
    page.wait_for_selector("#mg-resume")


def test_finish_early_matches_normal_log_for_sets_done(phone):
    page, _ = phone
    page.goto(H.ORIGIN + "/m/gym/s1")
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
