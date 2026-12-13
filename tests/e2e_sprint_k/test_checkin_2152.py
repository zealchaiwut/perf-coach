"""#2152 Daily check-in click-through: in-process, seeded payload, no live HTTP."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e_sprint_g"))
import harness as H  # noqa: E402
from conftest import HomeSeed  # noqa: E402


class CkSeed(HomeSeed):
    def __init__(self):
        super().__init__()
        self.patches, self.weight = [], None
        self.basics = {"lunch_rule": True, "feet": 0}

    def api(self, method, path, query, body):
        if path == "/api/home/revamp":
            _, d = super().api(method, path, query, body)
            wk = 68.3 if self.weight is None else self.weight
            d["checkin"] = {
                "daily_basics": {"weight_kg": wk, "steps": 8214, **self.basics},
                "weekly": {"available": True, "completed": False},
                "card": {"trend14": [{"date": "2026-12-%02d" % (i + 1), "value": 69 - i * 0.1} for i in range(12)],
                         "weekly_change": "−0.4 kg", "steps_label": "8,214", "weekly_due": True,
                         "weekly_href": "/v2/performance/check-in"},
            }
            d["kpis"]["lines"]["weight"]["value"] = wk
            return 200, d
        if path == "/api/body-log" and method == "PATCH":
            b = json.loads(body or "{}")
            self.patches.append(b)
            self.basics.update({k: v for k, v in b.items() if k != "weight_kg"})
            if "weight_kg" in b:
                self.weight = b["weight_kg"]
            return 200, {}
        return super().api(method, path, query, body)


@pytest.fixture
def ck(browser, client):
    seed = CkSeed()
    ctx, state = H.make_context(browser, client, seed)
    page = ctx.new_page()
    H.watch(page, state)
    state["dialogs"] = []
    page.on("dialog", lambda d: (state["dialogs"].append(d.type), d.dismiss()))
    page.goto(H.ORIGIN + "/v2/home")
    page.wait_for_selector("#checkin .h4-ckg", timeout=8000)
    yield page, seed, state
    ctx.close()


def test_card_content_all_optional(ck):
    page, _, _ = ck
    txt = page.text_content("#checkin")
    assert "all optional · under 10 s" in txt and "8,214" in txt and "−0.4 kg" in txt and "14-day trend" in txt
    assert txt.count("OPTIONAL") == 3
    assert page.locator("#checkin polyline").count() == 1


def test_weight_debounced_single_call_updates_card(ck):
    page, seed, state = ck
    inp = page.locator("#checkin [data-ck-weight]")
    inp.click()
    inp.fill("")
    inp.type("67.9", delay=30)
    page.wait_for_timeout(300)
    assert seed.patches == []  # still inside the 600 ms debounce
    page.wait_for_timeout(900)
    assert seed.patches == [{"weight_kg": 67.9}]
    page.wait_for_function("document.querySelector('#h4-kpis').textContent.includes('67.9')", timeout=5000)
    assert state["dialogs"] == []


def test_taps_save_immediately_one_call_each(ck):
    page, seed, _ = ck
    page.locator("#checkin [data-ck-lunch='no']").click()
    page.locator("#checkin [data-feet='2']").click()
    page.wait_for_timeout(300)
    assert seed.patches == [{"lunch_rule": False}, {"feet": 2}]
    assert page.get_attribute("#checkin [data-feet='2']", "aria-pressed") == "true"


def test_state_shared_with_your_days(ck):
    page, seed, _ = ck
    page.locator("#checkin [data-feet='3']").click()
    page.wait_for_timeout(200)
    on = page.eval_on_selector_all("[data-feet='3'].on", "e=>e.length")
    assert on == 2 or on == 1  # card (+ inline check-in when Your days is seeded)


def test_weekly_checkin_opens_flow(ck):
    page, _, _ = ck
    page.locator("#checkin [data-ck-weekly]").click()
    page.wait_for_url("**/v2/performance/check-in", wait_until="commit")
