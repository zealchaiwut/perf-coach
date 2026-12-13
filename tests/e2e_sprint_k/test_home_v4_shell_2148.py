"""#2148 Home v4 shell click-through: in-process, seeded payload, no live HTTP."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e_sprint_g"))
import harness as H  # noqa: E402


def open_home(page):
    page.goto(H.ORIGIN + "/v2/home")
    page.wait_for_selector("#h4-kpis a.h4-kpi", timeout=8000)


def test_header_chips_and_six_cards(home):
    page, state, _ = home
    open_home(page)
    assert page.inner_text("#h4-date") == "Sat 12 Dec"
    assert "Zeal" in page.inner_text("#h4-greet")
    assert page.locator("#h4-kpis .h4-kpi").count() == 6
    labels = [page.locator("#h4-kpis .h4-kpi").nth(i).get_attribute("aria-label") for i in range(6)]
    assert labels == ["Fitness", "Fatigue", "Freshness", "This week", "Next goal race", "Weight, open check-in"]
    assert "to review" in page.inner_text("#h4-chips")
    assert page.locator("#h4-kpis svg").count() >= 4
    # rows 3-6 stay skeleton slots in this ticket
    assert page.locator(".h4-slot").count() == 9
    assert H.real_errors(state) == [] and state["dialogs"] == []


def test_review_chip_scrolls_to_your_days(home):
    page, _, _ = home
    open_home(page)
    page.click("#h4-chips a.h4-chip--review")
    assert page.evaluate("location.hash") == "#your-days"


def test_weight_card_links_to_checkin_and_cards_clickable(home):
    page, _, _ = home
    open_home(page)
    page.click("#h4-kpis a[aria-label='Weight, open check-in']")
    assert page.evaluate("location.hash") == "#checkin"
    assert "71.2" in page.inner_text("#h4-kpis")


def test_phone_two_by_three(browser, client):
    from conftest import HomeSeed
    ctx, state = H.make_context(browser, client, HomeSeed(), width=390, height=844)
    page = ctx.new_page()
    open_home(page)
    xs = page.eval_on_selector_all("#h4-kpis .h4-kpi", "els=>els.map(e=>Math.round(e.getBoundingClientRect().left))")
    assert len(set(xs)) == 2
    ctx.close()
