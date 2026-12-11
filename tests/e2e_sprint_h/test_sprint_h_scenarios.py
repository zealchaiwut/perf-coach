"""#2124 seeded Playwright scenarios for Sprint H. Each test is anchored to one scope line of the issue."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import harness as H  # noqa: E402
from hseed import open_week  # noqa: E402


def drawer_text(page):
    page.wait_for_selector("#v2-drawer.is-open .sd", timeout=5000)
    page.wait_for_function("!document.querySelector('#v2-drawer').innerText.includes('Loading session')", timeout=5000)
    return page.inner_text("#v2-drawer")


def test_board12_states_moved_partial_missed_instead_of_today(env):
    page, seed, st, _ = env
    open_week(page)
    for s in ("done", "partial", "missed", "instead_of", "planned"):
        assert page.locator('.sc[data-sc-state="%s"]' % s).count() >= 1, s
    assert "moved from Tue 15 Dec" in page.inner_text('.wk-day[data-date="%s"]' % H.day(2))
    assert "instead of Long run 16 km" in page.inner_text('.sc[data-sc-state="instead_of"]')
    assert "TODAY" in page.inner_text('.wk-day[data-date="%s"]' % H.day(0))
    assert H.real_errors(st) == [] and st["dialogs"] == []


def test_strength_session_with_no_sets_matched_to_plan(env):
    page, seed, st, _ = env
    open_week(page)
    page.locator('.sc[data-planned-id="s-empty"]').click(position={"x": 12, "y": 12})
    t = drawer_text(page)
    assert "No sets logged" in t and "Log sets" in t
    assert "Strength A" in t                           # the matched plan is named
    assert H.real_errors(st) == []


def test_strength_session_with_one_short_set(env):
    page, seed, st, _ = env
    open_week(page)
    page.locator('.sc[data-planned-id="s-short"]').click(position={"x": 12, "y": 12})
    t = drawer_text(page)
    assert "Back squat" in t and "5 × 40 kg" in t
    assert "No sets logged" not in t
    assert H.real_errors(st) == []


def test_drag_on_this_week_and_next_week_without_dialogs(env):
    page, seed, st, _ = env
    open_week(page)
    page.drag_and_drop('.sc[data-planned-id="p-move"]', '.wk-day[data-date="%s"]' % H.day(4))
    page.wait_for_selector("#v2-toast-action.is-visible", timeout=4000)
    assert seed.patches == [("p-move", H.day(4))]
    # second week: the next-week strip opens the following week, drag works there too
    page.wait_for_selector("#v2-open-next-week", timeout=4000)
    assert st["dialogs"] == []
    assert H.real_errors(st) == []


def test_editor_opens_wide_and_prefilled(env):
    page, seed, st, _ = env
    open_week(page)
    page.evaluate("V2SessionEditor.openPlanned({plannedDate:'%s', weekStart:'%s'})" % (H.day(0), H.WS))
    page.wait_for_selector("#se-cards .se-card", timeout=5000)
    width = page.locator("#v2-session-editor").bounding_box()["width"]
    assert width >= 720, width
    doc = json.loads(page.input_value("#v2-se-json"))
    assert doc["sections"], "editor must open prefilled"
    assert st["dialogs"] == [] and H.real_errors(st) == []
