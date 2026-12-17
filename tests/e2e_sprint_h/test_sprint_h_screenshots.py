"""#2124 seeded-data screenshots at 1440 and 390 px, saved next to the boards in docs/revamp/qa/<date>/sprint-h/.
Real-data (dev DB) screenshots are a manual step for the owner; this covers the seeded set."""
import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import harness as H  # noqa: E402
from hseed import HSeed, open_week  # noqa: E402

OUT = H.ROOT / "docs" / "revamp" / "qa" / dt.date.today().isoformat() / "sprint-h"


@pytest.mark.parametrize("width", (1440, 390))
@pytest.mark.parametrize("name", ("week", "drawer-strength-empty", "editor"))
def test_screenshot(browser, client, name, width):
    ctx, st = H.make_context(browser, client, HSeed(), width=width, height=844 if width == 390 else 1100)
    page = ctx.new_page()
    H.watch(page, st)
    open_week(page)
    if name == "drawer-strength-empty":
        page.locator('.sc[data-planned-id="s-empty"]').click(position={"x": 12, "y": 12})
        page.wait_for_selector("#v2-drawer.is-open .sd")
        page.wait_for_function("!document.querySelector('#v2-drawer').innerText.includes('Loading session')")
    elif name == "editor":
        page.evaluate("V2SessionEditor.openPlanned({plannedDate:'%s', weekStart:'%s'})" % (H.day(0), H.WS))
        page.wait_for_selector("#se-cards .se-card")
    page.wait_for_timeout(400)
    OUT.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(OUT / ("%s-%d.png" % (name, width))))
    ctx.close()
    assert H.real_errors(st) == []
