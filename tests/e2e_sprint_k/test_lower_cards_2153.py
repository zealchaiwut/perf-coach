"""#2153 lower cards click-through: in-process, seeded payload (Sat 12 Dec 2026), no live HTTP."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e_sprint_g"))
import harness as H  # noqa: E402
from conftest import HomeSeed  # noqa: E402

import pytest  # noqa: E402

AX = [("End", 54, None), ("Spd", 54, None), ("Eco", 28, "focus"), ("Str", 23, "+1"), ("Mob", None, None), ("Dur", None, None), ("P/W", 40, None)]
LOWER = {
    "signal": {"axes": [{"axis": a.lower(), "label": a, "full": a, "now": n, "last": None if n is None else n - 1, "focus": m == "focus",
                         "moved": m if m and m != "focus" else None} for a, n, m in AX],
               "no_data": ["Mob", "Dur"], "moved": [{"label": "Str", "delta": "+1"}],
               "focus": {"label": "Economy", "score": 28, "advice": "Plyo + heavy calf raise is on Mon 14."}},
    "load": {"ratio_label": "0.97", "marker_pct": 44, "seg": {"low": 23, "safe_to": 38}, "scale": ["0.5", "0.8 · safe · 1.3", "1.8"],
             "trend": [1.0, 1.1, 0.9, 0.97], "runs_label": "3 easy · 3 quality", "advice": "Aim about 2 easy per quality run."},
    "trend": {"bars": [{"day": str(19 + i), "pct": 40 + i * 5, "cur": i == 7, "title": "300 TSS"} for i in range(8)], "avg_label": "avg 305 · km avg 38",
              "ladder": [{"day": str(19 + i), "pct": 30 + i * 5, "race": i in (0, 3), "cur": False, "title": "1:00"} for i in range(8)],
              "foot": "This week so far 107 TSS · 11.8 km."},
    "anchors": {"first": {"label": "Back squat", "value": 82, "change": "↑2", "up": True, "trend": [70, 75, 82]},
                "others": [{"label": "Heavy calf raise", "value": 40}]},
    "results": {"rows": [{"name": "Saucony 10K BKK", "meta": "25 Oct · 10.3 km", "time": "1:04:34"}], "next": "Adda Half tomorrow"},
}


class LowSeed(HomeSeed):
    def api(self, method, path, query, body):
        if path == "/api/home/revamp":
            _, d = super().api(method, path, query, body)
            d["lower_cards"] = LOWER
            return 200, d
        return super().api(method, path, query, body)


@pytest.fixture
def low(browser, client):
    ctx, state = H.make_context(browser, client, LowSeed())
    page = ctx.new_page()
    H.watch(page, state)
    page.goto(H.ORIGIN + "/v2/home")
    page.wait_for_selector("#results .h4-lift", timeout=8000)
    yield page, state
    ctx.close()


def test_cards_render_with_values_and_links(low):
    page, _ = low
    assert "Focus · Eco" in page.text_content("#signal") and "Mob, Dur: no data yet" in page.text_content("#signal")
    assert "Str +1" in page.text_content("#signal")
    assert "0.97" in page.text_content("#load") and "3 easy · 3 quality" in page.text_content("#load")
    assert page.locator("#trend .h4-bars > div").count() == 16 and page.locator("#trend .h4-cur").count() == 1
    assert "82" in page.text_content("#anchors") and "↑2" in page.text_content("#anchors")
    assert "1:04:34" in page.text_content("#results")
    for cid, href in (("signal", "/v2/performance"), ("load", "/v2/training/trends"), ("trend", "/v2/training/trends"),
                      ("anchors", "/v2/performance"), ("results", "/v2/performance?tab=season")):
        assert page.get_attribute("#%s .h4-open" % cid, "href") == href


def test_click_card_link_navigates(low):
    page, _ = low
    page.click("#signal .h4-open")
    page.wait_for_url("**/v2/performance*")


def test_radar_labels_at_least_11px_at_390(low):
    page, _ = low
    page.set_viewport_size({"width": 390, "height": 900})
    sizes = page.evaluate("""() => [...document.querySelectorAll('#signal .h4-rl, #signal .h4-rv')].map(t => {
        const b = t.getBoundingClientRect(), svg = t.ownerSVGElement.getBoundingClientRect();
        return parseFloat(getComputedStyle(t).fontSize) * (svg.width / 320); })""")
    assert sizes and min(sizes) >= 11
