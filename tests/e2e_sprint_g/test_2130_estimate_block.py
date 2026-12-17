"""#2130 Playwright: real clicks inside the editor drawer, live Estimate block, one total across card/drawer/editor. In-process only (seeded)."""
import json
import re
from pathlib import Path

import harness as H
from conftest import open_week

from backend.services.session_schema import validate_and_derive

QA = Path(__file__).resolve().parents[2] / "docs" / "revamp" / "qa" / "2026-12-13" / "sprint-i-2130"
MOCK = Path(__file__).resolve().parents[2] / "docs" / "revamp" / "mocks" / "v3" / "StrengthEditor.dc.html"
LIB = [{"name": "Plank", "groups": ["superset", "isometric"], "focus_tags": ["core"], "default_sets": 3, "default_reps": "30 s",
        "default_load": None, "tss_weight": 1.0, "race_week_safe": True}]
SEC_TSS = validate_and_derive(H.STRENGTH_JSON)["tss"]


def _seed(seed):
    """Seeded stand-in for the dev-data 'Light strength' on Mon 14 Dec (dev DB is not reachable from agent runs)."""
    seed.items["p-str"] = H.item("p-str", H.day(0), "Light strength", kind="strength", tss=SEC_TSS, duration_min=45)
    seed.dates["p-str"] = H.day(0)
    real = seed.api

    def api(method, path, query, body):
        if path == "/api/planned-sessions" and method == "GET" and query.get("from", [""])[0] == H.day(0):
            out = real(method, path, query, body)
            for d in out[1]["days"]:
                for r in d["planned"]:
                    if r["id"] == "p-str":
                        r["session_v2"] = H.STRENGTH_JSON
                        r["estimated_tss"] = SEC_TSS
            return out
        if path == "/api/plan/revamp-planned-editor/context":
            _, b = real(method, path, query, body)
            return 200, dict(b, library=LIB, name="Light strength", session_id="p-str",
                             tiles={"session_tss": SEC_TSS, "week_planned": 121.0, "week_target": 130.0})
        return real(method, path, query, body)

    seed.api = api


def _open(page):
    open_week(page)
    page.evaluate("V2SessionDrawer.open({plannedId:'p-str', kind:'strength', date:'%s', weekStart:'%s'})" % (H.day(0), H.WS))
    page.wait_for_selector("#v2-drawer.is-open .sd", timeout=5000)
    page.wait_for_function("!document.querySelector('#v2-drawer').innerText.includes('Loading session')", timeout=5000)


def _drawer_total(page):
    return page.inner_text("#v2-drawer")


def _edit(page):
    page.locator('#v2-drawer [data-sd-act="edit"]').click(timeout=3000)
    page.wait_for_selector("#se-estblock .se-estrow", timeout=4000)
    page.wait_for_timeout(300)


def _in_drawer(page, sel):
    """The real click point of `sel` must hit the element (or a child) — not the scrim or anything else."""
    return page.evaluate("""(sel) => {
      const el = document.querySelector(sel); const r = el.getBoundingClientRect();
      const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      return !!hit && el.contains(hit) && !!hit.closest('#v2-session-editor, #v2-drawer');
    }""", sel)


def _total(page):
    return int(re.search(r"~\d+ min · ~(\d+) TSS", page.inner_text("#se-estblock .se-esttot")).group(1))


def _sections_tss(page):
    return [int(re.search(r"(\d+) TSS", t).group(1)) for t in
            page.eval_on_selector_all("#se-estblock .se-estrow:not(.se-esttot) .se-estv", "e => e.map(x => x.textContent)")]


def test_clicks_land_inside_drawer_and_estimate_updates_in_place(env):
    page, seed, st, _ = env
    _seed(seed)
    _open(page)
    assert _in_drawer(page, '#v2-drawer [data-sd-act="edit"]')
    _edit(page)
    for sel in ("#se-add-ex", '[data-tab="form"]', '[data-tab="json"]'):
        assert _in_drawer(page, sel), sel
    # opens with one row per section; they add up to the total
    assert len(_sections_tss(page)) == 3
    assert sum(_sections_tss(page)) == _total(page)
    assert "Time × RPE factor" in page.inner_text("#se-estblock .se-estmeth")
    assert re.search(r"Week .* · 121 to \d+ TSS of 130 target|Week .* · \d+ TSS of 130 target", page.inner_text("#se-estblock .se-estweek"))
    before_total, before_secs, before_week = _total(page), _sections_tss(page), page.inner_text("#se-estblock .se-estweek")
    # click: + Exercise in the superset section (real picker click)
    page.locator('#se-cards .se-card[data-si="2"]').click()
    page.locator("#se-add-ex").click(timeout=3000)
    page.wait_for_selector("#se-picker:not([hidden]) .se-pk-item", timeout=3000)
    assert _in_drawer(page, "#se-pk-list .se-pk-item")
    page.locator("#se-pk-list .se-pk-item", has_text="Plank").click()
    page.wait_for_function("document.querySelector('#v2-se-json').value.includes('Plank')")
    page.wait_for_function("(t) => { const m = document.querySelector('#se-estblock .se-esttot').textContent.match(/~\\d+ min · ~(\\d+) TSS/); return m && +m[1] > t; }", arg=before_total, timeout=5000)
    after_total, after_secs, after_week = _total(page), _sections_tss(page), page.inner_text("#se-estblock .se-estweek")
    assert after_total > before_total and sum(after_secs) == after_total
    assert after_secs[2] > before_secs[2], (before_secs, after_secs)
    assert after_week != before_week
    # change a rep (Form/JSON input): total moves again, in place
    obj = json.loads(page.input_value("#v2-se-json"))
    obj["sections"][1]["exercises"][0]["sets"] = [{"reps": 12, "kg": 70}] * 6
    page.fill("#v2-se-json", json.dumps(obj))
    page.wait_for_function("(t) => { const m = document.querySelector('#se-estblock .se-esttot').textContent.match(/~\\d+ min · ~(\\d+) TSS/); return m && +m[1] !== t; }", arg=after_total, timeout=5000)
    assert sum(_sections_tss(page)) == _total(page)
    # invalid JSON keeps the last numbers, greyed
    keep = _total(page)
    page.fill("#v2-se-json", "{ nope")
    page.wait_for_selector("#se-estblock.is-stale", timeout=3000)
    assert _total(page) == keep
    assert H.real_errors(st) == []


def test_drawer_card_and_editor_show_same_total(env):
    page, seed, st, _ = env
    _seed(seed)
    _open(page)
    card = page.evaluate("document.querySelector('.sc[data-id=\"p-str\"], .sc[data-planned-id=\"p-str\"]')?.innerText || ''")
    assert card == "" or str(SEC_TSS) in card
    assert re.search(r"\b%d\s*TSS" % SEC_TSS, _drawer_total(page)), _drawer_total(page)
    _edit(page)
    assert _total(page) == SEC_TSS
    assert "~%d TSS" % SEC_TSS in page.inner_text("#se-est")


def test_screenshots_beside_board_copy(env, browser, client):
    page, seed, st, ctx = env
    _seed(seed)
    QA.mkdir(parents=True, exist_ok=True)
    for w, h in ((1440, 1100), (390, 844)):
        c, s2 = H.make_context(browser, client, seed, width=w, height=h)
        p = c.new_page()
        _open(p)
        _edit(p)
        p.screenshot(path=str(QA / ("estimate-page-%d.png" % w)))
        c.close()
        bc = browser.new_context(viewport={"width": w, "height": h})  # plain context: the board needs its own scripts
        bp = bc.new_page()
        bp.goto(MOCK.resolve().as_uri())
        bp.wait_for_timeout(800)
        bp.screenshot(path=str(QA / ("estimate-board-%d.png" % w)))
        bc.close()
    assert len(list(QA.glob("*.png"))) == 4
