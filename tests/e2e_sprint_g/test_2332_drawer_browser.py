"""#2332 Playwright (in-process, mocked API): drawer screenshots for board 22a states, keyboard, Skip/Discard + Undo."""
import json
from pathlib import Path

import harness as H
from conftest import open_week

QA = Path(__file__).resolve().parents[2] / "docs" / "revamp" / "qa" / "2026-12-23" / "sprint-2332"
QA.mkdir(parents=True, exist_ok=True)


def _seed(seed, state):
    real = seed.api
    seed.log = []
    state["reason"] = "user_off"
    seed.items["p-today"]["structure"] = {"duration_minutes": 30}
    seed.items["d-str"] = H.item("d-str", H.day(1), "Strength A", kind="strength", plan_source="draft", tss=30)
    seed.dates["d-str"] = H.day(1)

    def api(method, path, query, body):
        seed.log.append((method, path))
        if path == "/api/session-refine/availability":
            from backend.services.refine_session import availability_dict
            r = state["reason"]
            if r == "check_failed":
                return 500, {}
            return 200, availability_dict(r if r != "on" else None, 0)
        if path.endswith("/skip") and method == "POST":
            return 200, {"ok": True}
        if path.endswith("/unskip") and method == "POST":
            return 200, {"ok": True}
        if path == "/api/plan/drafts/d-str" and method == "DELETE":
            return 200, {"week_start": H.WS, "drafts": [{"id": "d-str"}]}
        if path.endswith("/restore-drafts"):
            return 200, {"ok": True}
        return real(method, path, query, body)
    seed.api = api


def _open(page, pid, date, kind="run"):
    page.evaluate("V2SessionDrawer.open({plannedId:%s, date:%s, kind:%s})" % (json.dumps(pid), json.dumps(date), json.dumps(kind)))
    page.wait_for_selector("#v2-drawer.is-open .sd-foot", timeout=5000)


def _shot(page, name):
    page.screenshot(path=str(QA / (name + ".png")))


def test_planned_run_read_only_and_screens(env):
    page, seed, st, _ = env
    _seed(seed, st)
    open_week(page)
    _open(page, "p-today", H.day(0))
    d = page.locator("#v2-drawer")
    assert d.locator("#sd-body select").count() == 0
    b = d.locator("#sd-consult")
    assert b.is_disabled() and b.get_attribute("title") == "Available after the session is done"
    foot = [t.strip() for t in d.locator(".sd-foot button").all_inner_texts()]
    assert foot == ["Skip", "Edit", "Done"], foot
    _shot(page, "planned-run")
    for reason in ("user_off", "server_off", "kill_switch", "limit", "check_failed"):
        st["reason"] = reason
        page.keyboard.press("Escape")
        _open(page, "p-today", H.day(0))
        page.wait_for_selector("#v2-drawer [data-sr-reason]", timeout=4000)
        a = page.locator("#v2-drawer [data-sr-reason]")
        tone = "red" if reason in ("server_off", "kill_switch", "check_failed") else "amber"
        assert tone in a.get_attribute("class"), (reason, a.get_attribute("class"))
        assert a.get_attribute("role") == ("alert" if tone == "red" else "status")
        if reason == "user_off":
            assert a.locator("a").inner_text() == "Turn on"
        _shot(page, "ai-" + reason)


def test_strength_draft_footer_and_discard_undo(env):
    page, seed, st, _ = env
    _seed(seed, st)
    open_week(page)
    _open(page, "d-str", H.day(1), "strength")
    d = page.locator("#v2-drawer")
    assert [t.strip() for t in d.locator(".sd-foot button").all_inner_texts()] == ["Discard", "Edit", "Keep"]
    _shot(page, "strength-draft")
    d.locator('[data-sd-act="discard"]').click()
    page.wait_for_selector("text=Draft discarded", timeout=4000)
    _shot(page, "discard-toast")
    page.get_by_role("button", name="Undo").click()
    page.wait_for_selector("text=Draft restored", timeout=4000)
    assert ("DELETE", "/api/plan/drafts/d-str") in seed.log
    assert any(p.endswith("/restore-drafts") for _, p in seed.log)


def test_skip_and_undo(env):
    page, seed, st, _ = env
    _seed(seed, st)
    open_week(page)
    _open(page, "p-today", H.day(0))
    page.locator('#v2-drawer [data-sd-act="skip"]').click()
    page.wait_for_selector("text=Skipped", timeout=4000)
    page.get_by_role("button", name="Undo").click()
    page.wait_for_selector("text=Skip undone", timeout=4000)
    assert ("POST", "/api/planned-sessions/p-today/unskip") in seed.log


def test_escape_returns_focus_and_skips_disabled(env):
    page, seed, st, _ = env
    _seed(seed, st)
    open_week(page)
    card = page.locator(".sc", has_text="Easy 30 min").first
    card.focus()
    _open(page, "p-today", H.day(0))  # the drawer remembers the focused card as its opener
    seen = []
    for _ in range(25):
        page.keyboard.press("Tab")
        seen.append(page.evaluate("document.activeElement && document.activeElement.id"))
    assert "sd-consult" not in seen and "sd-shot" not in seen, seen
    page.keyboard.press("Escape")
    page.wait_for_function("!document.querySelector('#v2-drawer.is-open')")
    assert page.evaluate("(() => { const a = document.activeElement; return !!a && !!a.closest && !!a.closest('.sc'); })()"), "focus did not return to the card"


def test_done_run_screenshot(env):
    page, seed, st, _ = env
    _seed(seed, st)
    open_week(page)
    page.evaluate("V2SessionDrawer.open({workoutId:'w-moved', kind:'run', date:%s})" % json.dumps(H.day(2)))
    page.wait_for_selector("#v2-drawer.is-open .sd-foot", timeout=5000)
    page.wait_for_timeout(500)
    assert page.locator("#v2-drawer #sd-consult").is_enabled()
    _shot(page, "done-run")
