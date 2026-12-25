"""#2188: Your days shows the next three days of planned/draft sessions, or an empty state. In-process only."""
import re
from datetime import date
from pathlib import Path

from backend.services import revamp_home as rh
from backend.services.home_cache import should_invalidate

TODAY = date(2026, 12, 14)  # Mon
DAYS_JS = Path("frontend/js/home-v4-days.js").read_text()
CSS = Path("frontend/css/home-v4-days.css").read_text()


def _it(d, name, status="planned", kind="run", **kw):
    return {"id": f"{d}-{name}", "date": d, "name": name, "status": status, "kind": kind, **kw}


def _board(items=(), drafts=(), start=date(2026, 12, 14)):
    from datetime import timedelta
    days = []
    for i in range(7):
        iso = (start + timedelta(days=i)).isoformat()
        days.append({"date": iso, "items": [x for x in items if x["date"] == iso]})
    return {"days": days, "drafts": list(drafts)}


def _next(board, nxt):
    return rh._v4_next_days(None, None, board, nxt, TODAY)


def test_tomorrow_is_just_the_first_item():
    g = _next(_board([_it("2026-12-15", "Easy")]), _board(start=date(2026, 12, 21)))
    assert [d["date"] for d in g["days"]] == ["2026-12-15"] and not g["empty"]


def test_up_to_three_days_ahead_drafts_and_kept():
    b = _board([_it("2026-12-16", "Tempo"), _it("2026-12-18", "Far")],
               [{**_it("2026-12-17", "Draft run", status="draft"), "planned_id": "d1"}])
    g = _next(b, _board(start=date(2026, 12, 21)))
    # #2389: Your days runs to the end of the board's week (Sun 20 Dec), like This week, so 18 Dec shows too
    assert [d["date"] for d in g["days"]] == ["2026-12-16", "2026-12-17", "2026-12-18"]
    st = {i["name"]: i["state"] for i in g["items"]}
    assert st == {"Tempo": "kept", "Draft run": "draft", "Far": "kept"}


def test_spills_into_next_week_board():
    nb = _board([_it("2026-12-21", "Mon run")], start=date(2026, 12, 21))
    t = date(2026, 12, 19)
    g = rh._v4_next_days(None, None, _board(start=date(2026, 12, 14)), nb, t)
    assert [d["date"] for d in g["days"]] == ["2026-12-21"]


def test_empty_state_names_next_planned_day():
    # #2389: a session later this week is listed (same days as This week); "empty" starts after the week
    g = _next(_board([_it("2026-12-19", "Later")]), _board(start=date(2026, 12, 21)))
    assert not g["empty"] and [d["date"] for d in g["days"]] == ["2026-12-19"]
    g = _next(_board(), _board([_it("2026-12-24", "Next week run")], start=date(2026, 12, 21)))
    assert g["empty"] and g["days"] == []
    assert g["until"] == "2026-12-24" and g["until_label"] == "Thu 24 Dec"
    assert g["draft_week"] == "2026-12-14"


def test_done_and_skipped_not_listed():
    g = _next(_board([_it("2026-12-15", "Done", status="done"), _it("2026-12-15", "Skip", status="skipped")]), _board(start=date(2026, 12, 21)))
    assert g["empty"]


def test_no_tomorrow_group_left():
    assert "_v4_tomorrow" not in Path("backend/services/revamp_home.py").read_text()
    assert 'g.kind === "tomorrow"' not in DAYS_JS


def test_frontend_wiring():
    for t in ("data-keep-draft", "data-edit-draft", "data-drop-draft", "Nothing planned until", "Draft the rest of the week", "/api/week-draft", "/api/plan/drafts/"):
        assert t in DAYS_JS
    assert not re.search(r"\b(alert|confirm|prompt)\(", DAYS_JS)
    assert "dashed" in CSS and "hover:none" in CSS and "prefers-reduced-motion" in CSS
    assert not re.search(r"font-size:(?:[0-9]|10)px", CSS)
    assert "transition:opacity" in CSS and "transition:all" not in CSS


def test_writes_invalidate_home_cache():
    assert should_invalidate("POST", "/api/week-draft")
    assert should_invalidate("POST", "/api/plan/drafts/x/accept")
    assert should_invalidate("DELETE", "/api/planned-sessions/x")


def test_bundle_in_step():
    assert "data-draft-week" in Path("frontend/js/home-bundle.js").read_text()
    assert ".h4-q--draft" in Path("frontend/css/home-bundle.css").read_text()
