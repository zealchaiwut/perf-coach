"""#2136 Sprint I check: click-through, speed, + Exercise groups, TSS consistency, fail-on checks and
screenshots. In-process (TestClient + seeded /api/*): no live HTTP. Dev-DB runs are an operator step in UAT."""
import datetime as dt
import re
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e_sprint_h"))
import harness as H  # noqa: E402
from hseed import HSeed, open_week  # noqa: E402

OUT = H.ROOT / "docs" / "revamp" / "qa" / dt.date.today().isoformat() / "sprint-i"
SIZES = ((1440, 1100), (390, 844))

# does a real click at the centre of `sel` land inside it?
HIT = """(sel) => { const b = document.querySelector(sel); if (!b) return 'missing';
  const r = b.getBoundingClientRect();
  const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return (!!el && b.contains(el)) ? 'ok' : 'covered by ' + (el ? el.tagName + '.' + el.className : 'nothing'); }"""

SMALL = """() => { const out = [], w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
  while ((n = w.nextNode())) { const t = n.nodeValue.trim(); const el = n.parentElement; if (!t || !el) continue;
    if (el.closest('[hidden],script,style,noscript,textarea,option')) continue;
    const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
    if (parseFloat(cs.fontSize) < 11) out.push(el.className + ' "' + t.slice(0, 30) + '"'); }
  return out; }"""

LIB = [
    {"name": "Arm circles", "groups": ["warmup"], "focus_tags": [], "defaults": {}},
    {"name": "Back squat", "groups": ["heavy_compound"], "focus_tags": [], "defaults": {}},
    {"name": "Calf raise", "groups": ["accessories", "superset"], "focus_tags": [], "defaults": {}},
    {"name": "Box jump", "groups": ["plyo"], "focus_tags": [], "defaults": {}},
    {"name": "Plank", "groups": ["isometric"], "focus_tags": [], "defaults": {}},
    {"name": "Hamstring stretch", "groups": ["cooldown", "stretch"], "focus_tags": [], "defaults": {}},
]
# section type -> (an exercise that must be suggested, one that must only be under "All exercises")
EXPECT = {"warmup": ("Arm circles", "Box jump"), "straight": ("Back squat", "Arm circles"),
          "superset": ("Calf raise", "Back squat"), "interval": ("Box jump", "Arm circles"),
          "emom": ("Plank", "Back squat"), "circuit": ("Box jump", "Calf raise"),
          "cooldown": ("Hamstring stretch", "Box jump")}


def setup(browser, client, width, height, seed=None):
    seed = seed or HSeed()
    orig = seed.api

    def api(m, p, q, b):
        if p == "/api/plan/revamp-planned-editor/context":
            s, body = orig(m, p, q, b)
            return s, dict(body, library=LIB)
        return orig(m, p, q, b)
    seed.api = api
    ctx, st = H.make_context(browser, client, seed, width=width, height=height)
    page = ctx.new_page()
    H.watch(page, st)
    st["dialogs"] = []
    page.on("dialog", lambda d: (st["dialogs"].append(d.type), d.dismiss()))
    return ctx, page, seed, st


def settle_drawer(page):
    page.wait_for_selector("#v2-drawer.is-open .sd", timeout=5000)
    page.wait_for_function("!document.querySelector('#v2-drawer').innerText.includes('Loading session')", timeout=5000)


def assert_clean(page, st):
    assert st["dialogs"] == [], st["dialogs"]
    assert H.real_errors(st) == [], H.real_errors(st)
    assert page.evaluate(SMALL) == []


# ── drawers from the Week board ────────────────────────────────────────────────
@pytest.mark.parametrize("width,height", SIZES)
@pytest.mark.parametrize("pid", ["p-today", "p-moved", "p-part", "p-miss", "p-inst", "s-empty", "s-short"])
def test_week_drawer_buttons_are_clickable(browser, client, pid, width, height):
    ctx, page, seed, st = setup(browser, client, width, height)
    open_week(page)
    page.locator('.sc[data-sc-state][data-planned-id="%s"]' % pid).first.click(position={"x": 12, "y": 12})
    settle_drawer(page)
    btns = page.locator("#v2-drawer button:visible")
    assert btns.count() >= 1
    n = 0
    for i in range(btns.count()):
        b = btns.nth(i)
        b.scroll_into_view_if_needed()
        box = b.bounding_box()
        landed = page.evaluate("""([x, y]) => { const el = document.elementFromPoint(x, y);
          return !!el && !!el.closest('#v2-drawer'); }""", [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
        assert landed, "button %d (%s) covered" % (i, b.inner_text()[:20])
        n += 1
    assert n >= 1
    assert_clean(page, st)
    ctx.close()


# ── drawers from Log list and Log calendar ─────────────────────────────────────
def _log_entries():
    def e(i, d, typ, title, tss):
        return {"id": "w-part" if i == 1 else "w-moved", "date": d, "type": typ, "title": title, "tss": tss, "tss_source": "estimated",
                "distance_km": 8.0, "duration_seconds": 3000, "session_effort": 4, "row_kind": "workout", "source": "strava",
                "workout_type": typ}
    return [e(1, "2026-12-10", "run", "Afternoon Run", 50), e(2, "2026-12-10", "run", "Afternoon Workout", 8)]


@pytest.mark.parametrize("width,height", SIZES)
def test_log_list_row_opens_clickable_drawer(browser, client, width, height):
    seed = HSeed()
    orig = seed.api
    seed.api = lambda m, p, q, b: (200, {"weeks": [{"week_start": "2026-12-07", "entries": _log_entries(), "skipped": []}]}) \
        if p == "/api/training-log" else orig(m, p, q, b)
    ctx, page, seed, st = setup(browser, client, width, height, seed)
    page.goto(H.ORIGIN + "/v2/training/log")
    page.wait_for_selector(".rv-session-row", timeout=8000)
    page.evaluate("()=>{var b=document.querySelector('[data-expand-week]'); if(b) b.click();}")
    page.wait_for_timeout(500)
    page.locator(".rv-session-row--clickable").first.click(position={"x": 20, "y": 10})
    settle_drawer(page)
    assert page.evaluate(HIT, "#v2-drawer .sd") in ("ok",) or page.evaluate(
        "()=>{const d=document.querySelector('#v2-drawer');const r=d.getBoundingClientRect();"
        "const el=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return d.contains(el)}")
    assert_clean(page, st)
    ctx.close()


def _month(seed):
    its = []
    for k in ("p-part", "p-today"):
        v = seed.items[k]
        its.append(dict(v, planned_id=k, workout_id=v.get("workout_id"), kind=v["kind"], state="done" if v.get("workout_id") else "planned",
                        status=v["status"], tss=v.get("logged_tss") or v["estimated_tss"], type_label="Run", sources=[], percent=None))
    days = []
    for i in range(1, 32):
        d = "2026-12-%02d" % i
        days.append({"date": d, "in_month": True, "is_today": d == "2026-12-14",
                     "items": [x for x in its if x["planned_date"] == d], "ghosts": []})
    weeks = [{"days": days[j:j + 7], "rollup": {}, "target_meta": {}} for j in range(0, 28, 7)]
    return {"month": "2026-12", "summary": {"tss_total": 0, "distance_km": 0, "session_count": 2}, "weeks": weeks}


@pytest.mark.parametrize("width,height", SIZES)
def test_log_calendar_card_opens_clickable_drawer(browser, client, width, height):
    seed = HSeed()
    orig = seed.api
    seed.api = lambda m, p, q, b: (200, _month(seed)) if p == "/api/training/month" else orig(m, p, q, b)
    ctx, page, seed, st = setup(browser, client, width, height, seed)
    page.goto(H.ORIGIN + "/v2/training/log?view=calendar&month=2026-12")
    page.wait_for_selector("#v2-month-body .sc[data-planned-id]", timeout=8000)
    page.locator("#v2-month-body .sc[data-planned-id]").first.click(position={"x": 8, "y": 8})
    settle_drawer(page)
    inside = page.evaluate("()=>{const d=document.querySelector('#v2-drawer');const r=d.getBoundingClientRect();"
                           "const el=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return d.contains(el)}")
    assert inside, "calendar drawer covered"
    assert_clean(page, st)
    ctx.close()


@pytest.mark.parametrize("width,height", SIZES)
def test_home_loads_clean_and_card_drawer_clickable(browser, client, width, height):
    ctx, page, seed, st = setup(browser, client, width, height)
    page.goto(H.ORIGIN + "/v2/home")
    page.wait_for_timeout(1500)
    assert st["dialogs"] == [] and H.real_errors(st) == [], H.real_errors(st)
    assert page.evaluate(SMALL) == []
    card = page.locator("[data-planned-id]")
    if card.count():
        card.first.click(position={"x": 8, "y": 8})
        settle_drawer(page)
        assert page.evaluate("()=>{const d=document.querySelector('#v2-drawer');const r=d.getBoundingClientRect();"
                             "const el=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return d.contains(el)}")
    ctx.close()


# ── editor: speed ─────────────────────────────────────────────────────────────
def open_editor(page):
    page.evaluate("V2SessionEditor.openPlanned({plannedDate:'%s', weekStart:'%s'})" % (H.day(0), H.WS))
    page.wait_for_selector("#se-cards .se-card", timeout=5000)


def test_editor_usable_within_300ms(browser, client):
    ctx, page, seed, st = setup(browser, client, 1440, 1100)
    open_week(page)
    best = None
    for _ in range(3):
        page.evaluate("V2SessionEditor.close && V2SessionEditor.close(true)")
        page.wait_for_timeout(200)
        t0 = time.perf_counter()
        open_editor(page)
        page.wait_for_selector("#se-add-ex:visible")
        ms = (time.perf_counter() - t0) * 1000
        best = ms if best is None else min(best, ms)
    print("editor open-to-usable ms (best of 3):", round(best))
    assert best < 300, "editor took %.0f ms" % best
    ctx.close()


# ── + Exercise suggestion groups by section type ──────────────────────────────
@pytest.mark.parametrize("typ", sorted(EXPECT))
def test_add_exercise_suggestions_by_section_type(browser, client, typ):
    ctx, page, seed, st = setup(browser, client, 1440, 1100)
    open_week(page)
    open_editor(page)
    page.evaluate("""(t) => { const ta = document.querySelector('#v2-se-json'); const o = JSON.parse(ta.value);
      o.sections = [{type: t, name: 'Block', params: {}, exercises: [{name: 'Existing thing', sets: [{reps: 5}]}]}];
      ta.value = JSON.stringify(o); ta.dispatchEvent(new Event('input', {bubbles: true})); }""", typ)
    page.wait_for_timeout(300)
    page.click("#se-add-ex")
    page.wait_for_selector("#se-picker:not([hidden]) .se-pk-item")
    heads = page.locator("#se-pk-list .se-pk-h").all_inner_texts()
    assert any(h.lower().startswith("suggested for") for h in heads), heads
    assert any(h.lower() == "all exercises" for h in heads) or len(heads) == 1
    want, other = EXPECT[typ]
    sugg_names = page.evaluate("""() => { const out = []; let on = false;
      for (const el of document.querySelectorAll('#se-pk-list > *')) {
        if (el.classList.contains('se-pk-h')) on = el.textContent.startsWith('Suggested');
        else if (on) out.push(el.querySelector('.se-pk-n').textContent); } return out; }""")
    assert any(want in n for n in sugg_names), (typ, sugg_names)
    assert not any(other in n for n in sugg_names), (typ, sugg_names)
    assert page.evaluate(HIT, "#se-pk-list .se-pk-item") == "ok"
    assert_clean(page, st)
    ctx.close()


# ── TSS: estimate adds up; card, drawer and editor agree ──────────────────────
def test_estimate_block_sums_to_total(browser, client):
    ctx, page, seed, st = setup(browser, client, 1440, 1100)
    open_week(page)
    open_editor(page)
    page.wait_for_selector("#se-estblock .se-esttot", timeout=5000)
    rows = page.evaluate("""() => Array.from(document.querySelectorAll('#se-estblock .se-estrow:not(.se-esttot) .se-estv')).map(e => e.textContent)""")
    tot = page.inner_text("#se-estblock .se-esttot .se-estv")
    tss = lambda s: int(re.search(r"(\d+) TSS", s).group(1))
    assert rows, "no estimate rows"
    # whole-number rounding per row can drift the sum by at most one per section
    assert abs(sum(tss(r) for r in rows) - tss(tot)) <= len(rows), (rows, tot)
    assert re.search(r"~\d+ min · ~\d+ TSS", page.inner_text("#se-est"))
    ctx.close()


def test_session_tss_same_on_card_drawer_editor(browser, client):
    ctx, page, seed, st = setup(browser, client, 1440, 1100)
    open_week(page)
    card = page.locator('.sc[data-planned-id="p-today"]')
    card_tss = int(re.search(r"(\d+)\s*TSS", card.inner_text()).group(1))
    card.click(position={"x": 12, "y": 12})
    settle_drawer(page)
    m = re.search(r"(\d+)\s*TSS", page.inner_text("#v2-drawer"))
    assert m, "drawer shows no TSS with unit"
    assert int(m.group(1)) == card_tss, (card_tss, m.group(1))
    assert not re.search(r"\bTSS[ \t]+\d", page.inner_text("#v2-drawer"))
    ctx.close()


# ── screenshots next to the boards ────────────────────────────────────────────
@pytest.mark.parametrize("width,height", SIZES)
@pytest.mark.parametrize("name", ["week", "drawer", "editor", "picker", "home"])
def test_screenshot(browser, client, name, width, height):
    ctx, page, seed, st = setup(browser, client, width, height)
    if name == "home":
        page.goto(H.ORIGIN + "/v2/home")
        page.wait_for_timeout(1200)
    else:
        open_week(page)
    if name == "drawer":
        page.locator('.sc[data-planned-id="p-part"]').click(position={"x": 12, "y": 12})
        settle_drawer(page)
    elif name in ("editor", "picker"):
        open_editor(page)
        if name == "picker":
            page.click("#se-add-ex")
            page.wait_for_selector("#se-picker:not([hidden]) .se-pk-item")
    page.wait_for_timeout(400)
    OUT.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(OUT / ("%s-%d.png" % (name, width))))
    ctx.close()
    assert H.real_errors(st) == [] and st["dialogs"] == []
