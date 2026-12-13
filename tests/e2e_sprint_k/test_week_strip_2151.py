"""#2151 This week strip click-through: in-process, seeded payload, no live HTTP."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e_sprint_g"))
import harness as H  # noqa: E402
from conftest import HomeSeed  # noqa: E402


def S(i, d, name, tss, color, **kw):
    return {"id": i, "date": d, "name": name, "label": name, "tss": tss, "color": color, **kw}


def day(d, dow, n, sessions, today=False):
    return {"date": d, "dow": dow, "day": n, "today": today, "sessions": sessions}


class WeekSeed(HomeSeed):
    def api(self, method, path, query, body):
        if path == "/api/home/revamp":
            _, d = super().api(method, path, query, body)
            d["week_strip"] = {"week_start": "2026-12-07", "range_label": "7 – 13 Dec", "done_tss": 107, "target_tss": 196, "km": 11.8,
                               "race_apart": 121, "pct": 55, "key": [{"id": k, "label": k} for k in ("easy", "quality", "strength", "race")],
                               "days": [day("2026-12-07", "Mon", 7, []),
                                        day("2026-12-08", "Tue", 8, [S("w1", "2026-12-08", "Evening Run", 36, "easy", workout_id="w1")]),
                                        day("2026-12-09", "Wed", 9, []),
                                        day("2026-12-10", "Thu", 10, [S("w2", "2026-12-10", "Afternoon Run", 50, "quality", workout_id="w2")]),
                                        day("2026-12-11", "Fri", 11, []),
                                        day("2026-12-12", "Sat", 12, [], today=True),
                                        day("2026-12-13", "Sun", 13, [S("r1", "2026-12-13", "Adda Half · C", 121, "race", planned_id="p1")])]}
            return 200, d
        if path.startswith("/api/workouts/") and path.endswith("/full"):
            return 200, {"id": path.split("/")[3], "name": "Evening Run", "workout_type": "run", "workout_date": "2026-12-08", "distance_km": 5.0}
        return super().api(method, path, query, body)


@pytest.fixture
def wk(browser, client):
    seed = WeekSeed()
    ctx, state = H.make_context(browser, client, seed)
    page = ctx.new_page()
    H.watch(page, state)
    state["dialogs"] = []
    page.on("dialog", lambda d: (state["dialogs"].append(d.type), d.dismiss()))
    page.goto(H.ORIGIN + "/v2/home")
    page.wait_for_selector("#week .h4-wk", timeout=8000)
    yield page, state
    ctx.close()


def test_strip_content_and_layout(wk):
    page, state = wk
    txt = page.text_content("#week")
    assert "7 – 13 Dec" in txt and "107" in txt and "/ 196 TSS" in txt and "11.8" in txt and "race 121 apart" in txt
    assert page.locator("#week .h4-wd").count() == 7
    assert page.locator("#week .h4-wd--today").count() == 1
    assert page.locator("#week .h4-wi--race").count() == 1
    assert page.locator("#week .h4-wi").count() == 3
    assert page.locator("#week .h4-wkkey span").count() == 4


def test_session_click_opens_drawer(wk):
    page, state = wk
    page.locator("#week [data-wk-session='w1']").click()
    page.wait_for_selector("#v2-drawer.is-open, #v2-drawer:not([hidden])", timeout=5000)
    assert state["dialogs"] == []


def test_day_click_opens_week_board_on_day(wk):
    page, _ = wk
    page.locator("#week [data-wk-day='2026-12-09']").click()
    page.wait_for_url("**/v2/training/plan?week=2026-12-09", wait_until="commit")


def test_phone_stacks_days(wk):
    page, _ = wk
    page.set_viewport_size({"width": 390, "height": 800})
    cols = page.eval_on_selector("#week .h4-wk", "e=>getComputedStyle(e).gridTemplateColumns.split(' ').length")
    assert cols == 1
