"""#2154 phone click-through at 390px: in-process, seeded payload, no live HTTP."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e_sprint_g"))
import harness as H  # noqa: E402
from conftest import HomeSeed  # noqa: E402

import pytest  # noqa: E402


@pytest.fixture
def phone(browser, client):
    ctx, state = H.make_context(browser, client, HomeSeed())
    page = ctx.new_page()
    H.watch(page, state)
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(H.ORIGIN + "/v2/home")
    page.wait_for_selector("#h4-kpis .h4-kpi .h4-big", timeout=8000)
    yield page, state
    ctx.close()


def test_no_horizontal_scroll(phone):
    page, _ = phone
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_order_and_two_column_kpis(phone):
    page, _ = phone
    ys = page.evaluate("""() => ['#h4-chips','#h4-kpis','#your-days','#next-race','#week','#checkin','#signal','#load','#trend','#anchors','#results']
        .map(s => document.querySelector(s).getBoundingClientRect().top)""")
    assert ys == sorted(ys)
    xs = page.evaluate("[...document.querySelectorAll('#h4-kpis .h4-kpi')].map(e => Math.round(e.getBoundingClientRect().left))")
    assert len(set(xs)) == 2


def test_buttons_are_40px_and_clickable(phone):
    page, _ = phone
    small = page.evaluate("""() => [...document.querySelectorAll('.h4-card button:not([disabled]), .h4-card .h4-open, .h4-chip')]
        .filter(e => e.offsetParent && e.getBoundingClientRect().height < 39.5).map(e => e.className)""")
    assert small == []
    page.click("#next-race .h4-link, #week .h4-wdh >> nth=0")
