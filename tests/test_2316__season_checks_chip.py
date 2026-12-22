"""#2316: season checks - future weeks only, plain words, one collapsed chip."""
from datetime import date
from pathlib import Path

from backend.services.v3_load_plan import build_load_plan, merge_v3_settings
from tests.test_v3_race_tss_season_plan import _fixture_races

SEASON = {"name": "S", "start": date(2026, 11, 30), "end": date(2027, 2, 28)}


def _plan(today, **kw):
    s = merge_v3_settings(kw)
    return build_load_plan(SEASON, s, today, ctl=41.0, races=_fixture_races())


def test_checks_are_plain_words_with_technical_tooltip():
    plan = _plan(date(2026, 11, 29), hours_available=2)
    assert plan["checks"] and len(plan["checks"]) == len(plan["warnings"])
    c = next(c for c in plan["checks"] if "held back" in c["text"])
    assert "load held back to" in c["text"] and "instead of" in c["text"]
    assert "capped by" not in c["text"]
    assert "capped by" in c["detail"]


def test_ended_weeks_have_no_checks():
    early = _plan(date(2026, 11, 29), hours_available=2)
    late = _plan(date(2027, 1, 20), hours_available=2)
    assert len(late["checks"]) < len(early["checks"])
    ended = {"%d %s" % (d.day, d.strftime("%b")) for d in
             (date.fromisoformat(w["week_start"]) if isinstance(w["week_start"], str) else w["week_start"]
              for w in late["weeks"]) if (d.toordinal() + 6) < date(2027, 1, 20).toordinal()}
    for c in late["checks"]:
        assert c["text"].split(" · ")[0] not in ended


def test_frontend_one_chip_not_banners():
    js = Path("frontend/js/v3-season.js").read_text()
    assert "data-checks-toggle" in js and "v3-checks-chip" in js
    assert "checks\" + \" \\u203A" not in js
    body = js[js.index("function renderPlanWarnings"):js.index("function renderPlanCard")]
    assert "v3-warn" not in body
