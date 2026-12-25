"""#2109 Playwright on seeded data: the five WeekScenarios cases, click to drawer per card type, drag + undo.
Board: docs/revamp/mocks/v3/WeekScenarios.dc.html. In-process only (see harness.py)."""
import harness as H
from conftest import open_week


def card(page, state, name=None):
    loc = page.locator('.sc[data-sc-state="%s"]' % state)
    return loc.filter(has_text=name) if name else loc.first


def drawer_text(page):
    page.wait_for_selector("#v2-drawer.is-open .sd", timeout=5000)
    page.wait_for_function("!document.querySelector('#v2-drawer').innerText.includes('Loading session')", timeout=5000)
    return page.inner_text("#v2-drawer")


# ── Scenario 1: done on a different day ───────────────────────────────────────
def test_scenario1_moved_sits_on_done_day_with_ghost_and_drawer(env):
    page, seed, st, _ = env
    open_week(page)
    wed = page.locator('.wk-day[data-date="%s"]' % H.day(2))
    tue = page.locator('.wk-day[data-date="%s"]' % H.day(1))
    assert "Evening Run" in wed.inner_text()
    assert "counts for Easy 35 min · moved from Tue 15 Dec" in wed.inner_text()
    assert "done Wed \u21b6" in tue.inner_text()          # ghost keeps the week in order
    wed.locator(".sc").first.click()
    t = drawer_text(page)
    assert "Counts for Easy 35 min planned Tue 15 Dec." in t
    assert "Matched by type (easy) and duration (38 vs 35 min), one day later." in t
    assert "Not this plan · unlink" in t and "Match another plan…" in t
    assert H.real_errors(st) == []


# ── Scenario 2: partly done ───────────────────────────────────────────────────
def test_scenario2_partial_card_and_drawer(env):
    page, seed, st, _ = env
    open_week(page)
    c = card(page, "partial")
    assert "58%" in c.inner_text()
    assert c.locator('[role="progressbar"]').get_attribute("aria-valuenow") == "58"
    c.click()
    t = drawer_text(page)
    assert "35 min of 1 h 00 · 45 of 78 TSS" in t
    assert "Why cut short?" in t
    for r in ("tired", "time", "pain", "weather"):
        assert r in t
    assert t.index("Count as done") < t.index("Unlink") < t.index("Keep as partial")


# ── Scenario 3: missed ────────────────────────────────────────────────────────
def test_scenario3_missed_card_and_drawer(env):
    page, seed, st, _ = env
    open_week(page)
    c = card(page, "missed")
    assert "Missed" in c.inner_text()
    for lbl in ("Log it", "Move", "Skip"):
        assert lbl in c.inner_text()
    c.click(position={"x": 12, "y": 12})
    t = drawer_text(page)
    assert "Log it" in t and "Move to…" in t and "Skip…" in t
    assert "Sat 19 Dec · 74 TSS" in t and "Mon 21 Dec · free" in t
    assert "Week effect: done 168 of 255 target · −15 TSS planned" in t
    for r in ("sick", "travel", "coach changed", "other"):
        assert r in t


# ── Scenario 4: different session instead ─────────────────────────────────────
def test_scenario4_instead_of_card_and_drawer(env):
    page, seed, st, _ = env
    open_week(page)
    c = card(page, "instead_of")
    assert "instead of Long run 16 km" in c.inner_text()
    c.click()
    t = drawer_text(page)
    assert "Move Long run 16 km to another day…" in t
    assert "It was a separate session" in t


# ── Scenario 5: today, not done yet ───────────────────────────────────────────
def test_scenario5_today_is_planned_never_missed(env):
    page, seed, st, _ = env
    open_week(page)
    # The clock is pinned to Mon 14 Dec: today's unfinished plan stays planned, with a TODAY chip on its column.
    today = page.locator('.wk-day[data-date="%s"]' % H.day(0))
    assert "TODAY" in today.inner_text()
    assert page.locator('.sc[data-sc-state="missed"]').count() == 1
    planned = card(page, "planned", "Easy 30 min")
    assert "Missed" not in planned.inner_text()
    planned.click()
    t = drawer_text(page)
    assert "Missed" not in t
    assert "Skip…" in t                                # a planned session's footer


# ── click to drawer, each card type ───────────────────────────────────────────
def test_click_each_card_type_opens_the_one_drawer(env):
    page, seed, st, _ = env
    open_week(page)
    kinds = [("done", "Evening Run"), ("partial", None), ("missed", None), ("instead_of", None), ("planned", "Long run 16 km"), ("done", "Strength A")]
    for state, name in kinds:
        card(page, state, name).click(position={"x": 12, "y": 12})
        drawer_text(page)
        assert page.locator("#v2-drawer.is-open").count() == 1
        page.keyboard.press("Escape")
        page.wait_for_selector("#v2-drawer.is-open", state="detached", timeout=3000)
    assert H.real_errors(st) == []


# ── drag and undo ─────────────────────────────────────────────────────────────
def test_drag_planned_card_to_another_day_then_undo(env):
    page, seed, st, _ = env
    page.on("dialog", lambda d: d.accept())
    open_week(page)
    src = page.locator('.sc[data-planned-id="p-move"]')
    dst = page.locator('.wk-day[data-date="%s"]' % H.day(4))
    src.drag_to(dst)
    page.wait_for_selector("#v2-toast-action.is-visible", timeout=4000)
    assert "Moved Long run 16 km to Fri 18 Dec" in page.inner_text("#v2-toast-action")
    assert seed.patches == [("p-move", H.day(4))]
    page.wait_for_selector('.wk-day[data-date="%s"] .sc[data-planned-id="p-move"]' % H.day(4))
    page.get_by_text("Undo", exact=True).click()
    page.wait_for_selector('.wk-day[data-date="%s"] .sc[data-planned-id="p-move"]' % H.day(6))
    assert seed.patches == [("p-move", H.day(4)), ("p-move", H.day(6))]
    assert H.real_errors(st) == []
