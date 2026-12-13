"""#2132 Log rows geometry in a real browser (in-process, no live HTTP; /api/* seeded)."""
import sys
from pathlib import Path
import pytest
from conftest import H, pw  # noqa

OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-13/2132"


def entry(i, date, typ, title, tss, effort=None):
    return {"id": "w%d" % i, "date": date, "type": typ, "title": title, "tss": tss, "tss_source": "estimated",
            "distance_km": 10.0 if typ == "run" else None, "duration_seconds": 3000, "session_effort": effort,
            "row_kind": "workout", "source": "strava"}


def payload():
    ents = [entry(1, "2026-12-10", "run", "Afternoon Run", 50, 5), entry(2, "2026-12-10", "run", "Afternoon Workout", 8, 3),
            entry(3, "2026-12-14", "strength", "Light strength", 12, None), entry(4, "2026-11-20", "run", "Long run", 120, 6),
            entry(5, "2026-11-19", "strength", "Strength A", 35, 4)]
    skipped = [dict(entry(9, "2026-12-09", "run", "Easy run", 0), row_kind="skipped_plan", id="plan:p9")]
    return {"weeks": [{"week_start": "2026-12-07", "entries": ents[:3], "skipped": skipped},
                      {"week_start": "2026-11-16", "entries": ents[3:], "skipped": []}]}


@pytest.mark.parametrize("width", [1440, 390])
def test_pills_adjacent_to_tss_and_aligned(browser, client, width):
    seed = H.Seed()
    orig = seed.api

    def api(m, p, q, b):
        if p == "/api/training-log":
            return 200, payload()
        return orig(m, p, q, b)
    seed.api = api
    ctx, state = H.make_context(browser, client, seed, width=width, height=844 if width == 390 else 1100)
    page = ctx.new_page()
    H.watch(page, state)
    page.goto(H.ORIGIN + "/v2/training/log")
    page.wait_for_selector(".rv-session-row", timeout=8000)
    page.wait_for_timeout(600)
    for ws in ("2026-12-07", "2026-11-16"):
        page.evaluate("ws=>{var b=document.querySelector('[data-expand-week=\"'+ws+'\"]'); if(b) b.click();}", ws)
    page.wait_for_timeout(600)
    res = page.evaluate("""()=>Array.from(document.querySelectorAll('.rv-session-row')).filter(r=>r.querySelector('.rv-session-right')).map(r=>{
      const g=r.querySelector('.rv-session-right'), t=r.querySelector('.rv-session-tss-block').getBoundingClientRect();
      const kids=Array.from(g.children).filter(c=>c!==r.querySelector('.rv-session-tss-block')&&c.getBoundingClientRect().width>0);
      const last=kids.length?kids[kids.length-1].getBoundingClientRect().right:null;
      return {title:(r.querySelector('.rv-session-title')||{}).textContent, tssRight:t.right, tssW:t.width, gap:last==null?null:t.left-last,
              cls:r.className, rowRight:r.getBoundingClientRect().right}})""")
    OUT.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(OUT / ("log-%d.png" % width)), full_page=True)
    print(res)
    assert len(res) >= 4, res
    full = [r for r in res if "skipped" not in r["cls"] and "missed" not in r["cls"]]
    for r in full:
        assert r["gap"] is None or r["gap"] <= 12.5, r
    rights = {round(r["tssRight"]) for r in full}
    assert len(rights) == 1, ("TSS column not aligned", res)
    ctx.close()
