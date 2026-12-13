"""#2131 Playwright: done strength drawer layout (rows on one line, tiles that do not wrap, pills together), real clicks. In-process only."""
from pathlib import Path

import harness as H
from conftest import open_week

QA = Path(__file__).resolve().parents[2] / "docs" / "revamp" / "qa" / "2026-12-13" / "sprint-i-2131"
MOCK = Path(__file__).resolve().parents[2] / "docs" / "revamp" / "mocks" / "v3" / "StrengthSession.dc.html"


def _sec(badge, style, name, meta, rows):
    return {"badge": badge, "badgeStyle": style, "name": name, "meta": meta, "rows": rows}


def _row(label, name, *chips):
    return {"label": label, "name": name, "chips": [{"text": t, "status": s} for t, s in chips]}


BOARD = {"state": "done", "last3": None,
         "tiles": [{"label": "Time", "value": "29 min", "sub": "plan 25"}, {"label": "Volume", "value": "3,410 kg", "sub": "plan 3,500"},
                   {"label": "Sets", "value": "27 / 28", "sub": "1 short"}, {"label": "RPE", "value": "5", "sub": "plan 6"},
                   {"label": "TSS", "value": "12", "sub": "time × RPE"}],
         "sections": [
             _sec("WARM-UP", "background:#e3f6dc;color:#2d5e10", "Warm-up", "6 min", [_row("1", "Arm circles + band pull-apart", ("2 × 15", "ok")), _row("2", "90/90 hip switch", ("2 × 10 /side", "ok"))]),
             _sec("STRAIGHT SETS", "background:#0b1530;color:#e4ff52", "Heavy", "rest 2:00", [_row("1", "Back squat", ("3 × 5 @ 70 kg", "ok"), ("4 @ 70 kg", "low")), _row("2", "Plank", ("4 min", "ok"))]),
             _sec("SUPERSET", "background:#ece8fb;color:#4b2a9a", "Superset A", "3 rounds", [_row("A1", "Bulgarian split squat", ("3 × 8 /side @ 16 kg", "ok")), _row("A2", "Heavy calf raise", ("2 × 8 @ 40 kg", "ok"), ("10 @ 40 kg", "low"))]),
         ]}


def _seed(seed):
    real = seed.api

    def api(method, path, query, body):
        if path == "/api/workouts/w-day" and method == "GET":
            return 200, {"id": "w-day", "name": "Afternoon Workout", "workout_date": "2026-12-10", "workout_type": "strength", "source": "logged",
                         "start_time": None, "session_effort": 5, "plan_match": {"planned_id": "p1", "planned_name": "Light strength", "source": "coach"},
                         "strength_board": BOARD}
        if path == "/api/workouts/w-day/session-versions":
            return 200, {"versions": []}
        return real(method, path, query, body)

    seed.api = api


def _open(page):
    open_week(page)
    page.evaluate("V2SessionDrawer.open({workoutId:'w-day', kind:'strength', date:'2026-12-10'})")
    page.wait_for_selector("#v2-drawer.is-open .sd-tile", timeout=5000)
    page.wait_for_function("!document.querySelector('#v2-drawer').innerText.includes('Loading')", timeout=5000)
    page.wait_for_selector("#v2-drawer .sd-ex", timeout=3000)


def _no_wrap_checks(page):
    # no tile value wraps: every tile value is one line tall
    heights = page.eval_on_selector_all("#v2-drawer .sd-tiles5 .sd-tile b", "els => els.map(e => [e.getBoundingClientRect().height, e.scrollWidth - e.clientWidth])")
    assert heights and all(h < 30 and over <= 1 for h, over in heights), heights
    assert page.eval_on_selector_all("#v2-drawer .sd-tiles5 .sd-tile .sd-sp", "els => els.every(e => e.getBoundingClientRect().height < 20)")


def test_rows_one_line_tiles_five_in_row_and_clicks_inside_drawer(env):
    page, seed, st, _ = env
    _seed(seed)
    _open(page)
    # five tiles in one row at drawer width
    tops = page.eval_on_selector_all("#v2-drawer .sd-tiles5 .sd-tile", "els => els.map(e => Math.round(e.getBoundingClientRect().top))")
    assert len(tops) == 5 and len(set(tops)) == 1
    _no_wrap_checks(page)
    # Time tile: value and unit on one line, one sub line
    t0 = page.locator("#v2-drawer .sd-tiles5 .sd-tile").first
    assert t0.locator("b .sd-num").inner_text() == "29" and t0.locator("b .sd-unit").inner_text() == "min"
    assert t0.locator(".sd-sp").inner_text() == "plan 25"
    # exercise rows: label, name and chips share one vertical centre
    rows = page.eval_on_selector_all("#v2-drawer .sd-ex", """els => els.map(e => {
        const c = s => { const r = e.querySelector(s); if (!r) return null; const b = r.getBoundingClientRect(); return b.top + b.height / 2; };
        const sets = e.querySelector('.sd-sets');
        return [c('.sd-lab'), c('.sd-en'), sets ? c('.sd-sets') : null, sets ? sets.getBoundingClientRect().left - e.querySelector('.sd-en').getBoundingClientRect().right : 0];
    })""")
    for lab, name, sets, gap in rows:
        assert abs(lab - name) <= 3, rows
        if sets is not None:
            assert abs(sets - name) <= 12 and gap >= 0, rows       # chips right of the name, not under it
    # pills sit together, left-aligned under the date
    box = page.locator("#v2-drawer #sd-pills").bounding_box()
    sub = page.locator("#v2-drawer .sd-sub").first.bounding_box()
    assert box["y"] >= sub["y"] and abs(box["x"] - sub["x"]) <= 2
    texts = page.locator("#v2-drawer #sd-pills > *").all_inner_texts()
    assert texts[0].strip() == "Strength" and texts[1].startswith("RPE"), texts
    # real clicks land inside the drawer: RPE pill opens its menu, Edit button hits the footer
    page.locator('#v2-drawer #sd-pills [data-tag="rpe"]').click(timeout=3000)
    page.wait_for_selector(".rv-tag-menu", timeout=3000)
    page.keyboard.press("Escape")
    page.locator('#v2-drawer [data-sd-act="more"]').click(timeout=3000)   # Playwright fails if another element intercepts
    assert not st.get("dialogs")


def test_narrow_390_tiles_3_plus_2_and_screenshots_beside_board(env, browser, client):
    page, seed, st, _ = env
    _seed(seed)
    QA.mkdir(parents=True, exist_ok=True)
    for w, h in ((1440, 1100), (390, 844)):
        c, _s = H.make_context(browser, client, seed, width=w, height=h)
        p = c.new_page()
        _open(p)
        _no_wrap_checks(p)
        if w == 390:
            tops = p.eval_on_selector_all("#v2-drawer .sd-tiles5 .sd-tile", "els => els.map(e => Math.round(e.getBoundingClientRect().top))")
            assert len(set(tops)) == 2 and tops.count(tops[0]) == 3, tops      # 3 + 2 below 520 px
            assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        p.screenshot(path=str(QA / ("drawer-page-%d.png" % w)))
        c.close()
        bc = browser.new_context(viewport={"width": w, "height": h})
        bp = bc.new_page()
        bp.goto(MOCK.resolve().as_uri())
        bp.wait_for_timeout(800)
        bp.screenshot(path=str(QA / ("drawer-board-%d.png" % w)))
        bc.close()
    assert len(list(QA.glob("*.png"))) == 4
