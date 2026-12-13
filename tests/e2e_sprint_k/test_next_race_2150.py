"""#2150 Next goal race card click-through: in-process, seeded payload (Sat 12 Dec 2026), no live HTTP."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e_sprint_g"))
import harness as H  # noqa: E402
from conftest import HomeSeed  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-13/2150"


def spl(n, lab, km=5.0):
    return {"km": km, "split_sec": 1635, "label": lab}


RACE = {
    "available": True, "id": "r-bang", "name": "Bangsaen21", "priority": "B", "role_label": "PB attempt", "note": None,
    "date_long": "Sun 20 Dec", "start_time": None, "distance_label": "21.1", "distance_name": "Half marathon",
    "days_to_race": 8, "ring_pct": 71, "goal_label": "1:55:00", "estimate_label": "1:58:20",
    "goal_pace_label": "5:27 /km", "estimate_pace_label": "5:36 /km", "goal_gap_label": "3:20 · 9 s/km",
    "gap_bar": {"goal_pct": 18, "est_pct": 78, "from_pct": 18, "to_pct": 78},
    "goal_splits": [spl(1, "27:15"), spl(2, "27:15"), spl(3, "27:15"), spl(4, "27:15"), spl(5, "6:00", 1.1)],
    "splits_note": {"km": 1.1, "label": "6:00"},
    "same_distance_trend": {"last_race": {"actual_label": "2:06:41", "name": "Nan Marathon (Half)", "date_label": "1 Nov"}},
    "checklist": [{"state": "done", "text": "Adda Half Sun 13"}, {"state": "todo", "text": "Bangsaen21 week target 110 TSS"}],
    "season_today": "12 Dec",
    "season_line": [{"id": "a", "priority": "C", "name": "Adda Half", "date_label": "13 Dec", "days_to_race": 1},
                    {"id": "r-bang", "priority": "B", "name": "Bangsaen21", "date_label": "20 Dec", "days_to_race": 8},
                    {"id": "o", "priority": "A", "name": "Osaka", "date_label": "28 Feb", "days_to_race": 78}],
}


class RaceSeed(HomeSeed):
    def api(self, method, path, query, body):
        if path == "/api/home/revamp":
            _, d = super().api(method, path, query, body)
            d["next_race"] = RACE
            return 200, d
        return super().api(method, path, query, body)


@pytest.mark.parametrize("width", [1440, 390])
def test_card_renders_and_opens_season(browser, client, width):
    ctx, state = H.make_context(browser, client, RaceSeed(), width=width, height=844 if width == 390 else 1100)
    page = ctx.new_page()
    H.watch(page, state)
    page.goto(H.ORIGIN + "/v2/home")
    page.wait_for_selector("#next-race .h4-gap", timeout=8000)
    page.wait_for_timeout(2000)
    txt = page.inner_text("#next-race")
    for s in ("Season", "Bangsaen21", "B · PB attempt", "Sun 20 Dec · 21.1 km", "3:20 · 9 s/km", "1:55:00", "1:58:20",
              "goal · 5:27 /km", "est · 5:36 /km", "last 1.1 km 6:00", "2:06:41", "Adda Half", "1 d", "Osaka", "78 d", "Today"):
        assert s in txt, s
    assert "NEXT GOAL RACE" in txt.upper()
    assert page.get_attribute("#next-race .h4-tick", "style").count("--h4n:8") == 1
    assert page.locator("#next-race .h4-splits span").count() == 4
    assert page.locator("#next-race .h4-ck span").count() == 2
    OUT.mkdir(parents=True, exist_ok=True)
    page.locator("#next-race").screenshot(path=str(OUT / ("card-%d.png" % width)))
    page.click("#next-race [data-race-open]")
    page.wait_for_url("**/v2/performance**", timeout=8000)
    assert "tab=season" in page.url and "race=r-bang" in page.url
    ctx.close()
