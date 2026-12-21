"""#2134 Playwright click-through: Keep, Edit, discard, Keep all drafts and Undo on the week board. In-process only (seeded)."""
import json
import re

import harness as H
from conftest import open_week


def _draft(pid, d, name):
    return {"planned_id": pid, "id": pid, "planned_date": d, "name": name, "kind": "run", "status": "draft", "plan_source": "draft",
            "duration_min": 40, "tss": 40, "estimated_tss": 40}


def _seed(seed):
    seed.drafts = {"d1": _draft("d1", H.day(2), "Easy 40 min"), "d2": _draft("d2", H.day(3), "Tempo 30 min"),
                   "d3": _draft("d3", H.day(5), "Long run 14 km")}
    seed.kept, seed.calls = [], []
    real = seed.api

    def api(method, path, query, body):
        if path == "/api/plan/revamp-week":
            st, payload = real(method, path, query, body)
            payload["board"]["drafts"] = list(seed.drafts.values())
            payload["board"]["draft_tss"] = sum(d["tss"] for d in seed.drafts.values())
            return st, payload
        m = re.fullmatch(r"/api/plan/drafts/([^/]+)/accept", path)
        if m:
            seed.calls.append(("keep", m.group(1)))
            seed.drafts.pop(m.group(1), None)
            return 200, {}
        if path.endswith("/accept-drafts"):
            ids = list(seed.drafts)
            seed.kept = {k: seed.drafts.pop(k) for k in ids}
            seed.calls.append(("keep-all", ids))
            return 200, {"week_start": H.WS, "accepted": len(ids), "ids": ids}
        if path.endswith("/revert-drafts"):
            ids = json.loads(body or "{}").get("ids", [])
            seed.calls.append(("revert", ids))
            for i in ids:
                seed.drafts[i] = seed.kept[i]
            return 200, {"week_start": H.WS, "reverted": len(ids)}
        m = re.fullmatch(r"/api/planned-sessions/(d\d)", path)
        if m and method == "DELETE":
            seed.calls.append(("discard", m.group(1)))
            seed.drafts.pop(m.group(1), None)
            return 200, {}
        return real(method, path, query, body)

    seed.api = api


def _card(page, pid):
    return page.locator('.sc[data-sc-state="draft"][data-planned-id="%s"]' % pid)


def _hover_btn(page, pid, act):
    c = _card(page, pid)
    c.hover()
    return c.locator('[data-sc-act="%s"]' % act)


def test_draft_actions_click_through(env):
    page, seed, st, _ = env
    _seed(seed)
    open_week(page)
    assert page.locator('.sc[data-sc-state="draft"]').count() == 3
    # hidden until hover, visible on hover (mouse pointer, not touch)
    assert not page.locator('[data-sc-state="draft"][data-planned-id="d1"] [data-sc-act="keep"]').is_visible()
    # Edit: real click reaches the button (no overlay) and opens the editor for that draft
    page.evaluate("window.__edit = null; window.V2SessionEditor = window.V2SessionEditor || {}; window.V2SessionEditor.openPlanned = function (o) { window.__edit = o.sessionId; }; 0")
    _hover_btn(page, "d1", "edit").click(timeout=3000)
    assert page.evaluate("window.__edit") == "d1"
    # Keep one
    _hover_btn(page, "d1", "keep").click(timeout=3000)
    page.wait_for_function("document.querySelectorAll('.sc[data-sc-state=\"draft\"]').length === 2", timeout=4000)
    assert ("keep", "d1") in seed.calls
    # Discard one
    _hover_btn(page, "d2", "discard").click(timeout=3000)
    page.wait_for_function("document.querySelectorAll('.sc[data-sc-state=\"draft\"]').length === 1", timeout=4000)
    assert ("discard", "d2") in seed.calls


def test_keep_all_then_undo(env):
    page, seed, st, _ = env
    _seed(seed)
    open_week(page)
    page.locator("#v2-week-more").click(timeout=3000)
    page.locator("#v3-draft-accept-all").click(timeout=3000)
    page.wait_for_function("document.querySelectorAll('.sc[data-sc-state=\"draft\"]').length === 0", timeout=4000)
    assert seed.calls[0][0] == "keep-all"
    page.locator("#rv-undo-btn").click(timeout=3000)
    page.wait_for_function("document.querySelectorAll('.sc[data-sc-state=\"draft\"]').length === 3", timeout=4000)
    assert seed.calls[-1] == ("revert", ["d1", "d2", "d3"])
    assert page.locator("#rv-undo-toast").count() == 0


def test_screenshots_beside_boards_and_subtitle_readable(env, browser, client):
    from pathlib import Path
    qa = Path(H.ROOT) / "docs" / "revamp" / "qa" / "2026-12-13" / "sprint-i-2134"
    mocks = Path(H.ROOT) / "docs" / "revamp" / "mocks" / "v3"
    qa.mkdir(parents=True, exist_ok=True)
    page, seed, st, _ = env
    _seed(seed)
    for w, h in ((1440, 1100), (390, 844)):
        c, _s = H.make_context(browser, client, seed, width=w, height=h)
        p = c.new_page()
        open_week(p)
        assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        # subtitle is not clipped: its text fits inside its own box
        sub = p.locator(".wk-sub").first
        assert sub.evaluate("e => e.scrollWidth <= e.clientWidth + 1")
        p.screenshot(path=str(qa / ("week-page-%d.png" % w)), full_page=True)
        c.close()
        for name in ("TrainingWeekV2", "TrainingWeekStates"):
            bc = browser.new_context(viewport={"width": w, "height": h})
            bp = bc.new_page()
            bp.goto((mocks / (name + ".dc.html")).resolve().as_uri())
            bp.wait_for_timeout(800)
            bp.screenshot(path=str(qa / ("board-%s-%d.png" % (name, w))), full_page=True)
            bc.close()
    assert len(list(qa.glob("*.png"))) == 6
