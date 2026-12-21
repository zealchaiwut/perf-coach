"""#2261 Blocked dates: mode, validation (422), plan/draft honour mode, no browser dialogs."""
from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from backend.services.v3_load_plan import _blocked_ranges, merge_v3_settings, validate_blocked_ranges
from backend.services.week_draft import draft_week

REPO = Path(__file__).resolve().parents[1]
JS = (REPO / "frontend/js/v3-season.js").read_text()
LIB = (REPO / "frontend/js/lib/blocked-dates.js").read_text()


def _r(s, e, label="Travel", mode=None):
    d = {"start": s, "end": e, "label": label}
    if mode:
        d["mode"] = mode
    return d


def test_missing_mode_reads_as_none():
    assert _blocked_ranges({"blocked_ranges": [_r("2026-12-27", "2027-01-01")]})[0][3] == "none"
    assert _blocked_ranges({"blocked_ranges": [_r("2026-12-27", "2027-01-01", mode="easy")]})[0][3] == "easy"


@pytest.mark.parametrize("items,field", [
    ([_r("2026-12-30", "2026-12-27")], "end"),
    ([_r("2026-12-27", "2027-01-05"), _r("2027-01-03", "2027-01-09")], "blocked_ranges[1]"),
    ([_r("2026-01-01", "2027-06-01")], "end"),
    ([_r("2026-12-27", "2026-12-28", label="x" * 31)], "label"),
    ([_r("2026-12-27", "2026-12-28", mode="rest")], "mode"),
])
def test_validation_rejects(items, field):
    err = validate_blocked_ranges(items)
    assert err and field in err["field"]


def test_validation_accepts_valid():
    assert validate_blocked_ranges([_r("2026-12-27", "2027-01-01", mode="easy"), _r("2027-02-01", "2027-02-03")]) is None


def _plan(mode):
    from backend.services.v3_load_plan import build_load_plan
    from tests.test_v3_race_tss_season_plan import _fixture_races

    season = {"name": "S", "start": date(2026, 11, 30), "end": date(2027, 2, 28)}
    cfg = merge_v3_settings({"blocked_ranges": [_r("2026-12-28", "2027-01-03", mode=mode)]})
    return build_load_plan(season, cfg, date(2026, 11, 29), ctl=41.0, races=_fixture_races())


def _days_for(plan, ws):
    for w in plan["weeks"]:
        if w["week_start"] == ws:
            return w["days"]
    return None


def test_build_plan_none_vs_easy():
    none_p, easy_p = _plan("none"), _plan("easy")
    nd = _days_for(none_p, date(2026, 12, 28))
    ed = _days_for(easy_p, date(2026, 12, 28))
    assert nd and ed
    assert {d["phase"] for d in nd} == {"blocked"}
    assert {d["phase"] for d in ed} == {"recovery"}


def _draft(phase_days):
    return draft_week(date(2026, 12, 28), phase="build", target_tss=300, training_tss=300,
                      settings=merge_v3_settings({}), races=[], days=phase_days)


def _days(kind):
    out = []
    for i in range(7):
        ph = kind if i < 3 else "build"
        out.append({"date": (date(2026, 12, 28) + timedelta(days=i)).isoformat(), "phase": ph})
    return out


def test_draft_none_gets_nothing_easy_gets_easy_runs():
    none_specs = _draft(_days("blocked"))
    easy_specs = _draft(_days("recovery"))
    first3 = {date(2026, 12, 28) + timedelta(days=i) for i in range(3)}
    assert not [s for s in none_specs if s["planned_date"] in first3]
    easy3 = [s for s in easy_specs if s["planned_date"] in first3 and s["session_type"] == "run"]
    assert easy3 and all((s["structure"] or {}).get("run_subtype") == "easy" for s in easy3)


def test_no_browser_dialogs_in_v3_season_js():
    for tok in ("prompt(", "alert(", "confirm("):
        assert not re.search(r"(?<![\w.])" + re.escape(tok), JS), tok
    assert "v3-add-block" not in JS
    assert "BlockedDates" in JS and "Blocked dates" in JS


def test_component_keyboard_and_dialog_free():
    for tok in ("prompt(", "alert(", "confirm("):
        assert tok not in LIB
    for k in ("ArrowLeft", "Enter", "Escape"):
        assert k in LIB


def _client():
    from fastapi.testclient import TestClient
    from backend.main import app
    return TestClient(app)


@pytest.mark.parametrize("path,method", [("/api/plan-settings", "put"), ("/api/load-plan/preview", "post"), ("/api/load-plan/apply", "post")])
def test_endpoints_reject_anonymous_not_500(path, method):
    r = getattr(_client(), method)(path, json={"blocked_ranges": []})
    assert r.status_code in (401, 403)


def test_422_inline_message_through_endpoints():
    import uuid
    from backend.auth import resolve_user
    from backend.main import app
    from backend.models import User

    app.dependency_overrides[resolve_user] = lambda: User(id=uuid.uuid4(), name="t")
    try:
        c = _client()
        bad = {"blocked_ranges": [_r("2026-12-30", "2026-12-27")]}
        for path, method in (("/api/plan-settings", "put"), ("/api/load-plan/preview", "post"), ("/api/load-plan/apply", "post")):
            r = getattr(c, method)(path, json=bad)
            assert r.status_code == 422, path
            assert r.json()["detail"]["error"]
    finally:
        app.dependency_overrides.pop(resolve_user, None)
