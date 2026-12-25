"""#2336 Performance > Season as board 22e: race tabs + History, Use switch, compact ladders, Add to plan popover,
vertical goal ladder. Static contracts on the JS/CSS plus in-process API checks (TestClient, no live HTTP)."""
import re
import subprocess
import uuid
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.auth import resolve_user
from backend.main import app
from backend.models import User
from backend.routers import v3_season
from backend.services import ladder_state as ls, week_draft as wd
from tests._sqlite_seed__2128 import make_engine

REPO = Path(__file__).resolve().parent.parent
JS = (REPO / "frontend/js/v3-season.js").read_text()
CSS = (REPO / "frontend/css/v3.css").read_text()
UID = uuid.uuid4()
WS = date(2026, 12, 21)


# ---- Races card -------------------------------------------------------------------------------------------------
def test_tabs_replace_earlier_row_and_filter_chips():
    assert "Earlier ·" not in JS and "v3-earlier" not in JS
    assert "data-hist-filter" not in JS and "v3-hist-filter" not in JS
    assert 'data-race-tab="' in JS and '"Upcoming"' in JS and '"History"' in JS


def test_history_columns_last_four_show_all_newest_first():
    for h in ("Date", "Race", "Chip", "Estimate", "Error", "Use"):
        assert f'v3-hd">{h}<' in JS
    assert "HIST_LIMIT = 4" in JS and '"Show all " + past.length' in JS
    assert "String(b.date || b.race_date) < String(a.date || a.race_date) ? -1 : 1" in JS  # newest first
    assert "data-select-race" in JS.split("function histRowHtml")[1].split("function raceRowHtml")[0]  # row opens detail


def test_use_switch_calls_exclude_route_and_dash_without_calibration():
    hist = JS.split("function histRowHtml")[1].split("function raceRowHtml")[0]
    assert 'role="switch"' in hist and "r.has_calibration" in hist and "v3-use-none" in hist
    assert "/calibration/exclude" in JS and "excluded: excl" in JS


def test_backcast_is_a_marker_not_wrapped_word():
    hist = JS.split("function histRowHtml")[1].split("function raceRowHtml")[0]
    assert "(backcast)" not in hist and "v3-bc" in hist and 'title="Backcast' in hist


def test_tab_kept_for_session_and_history_when_no_upcoming():
    body = JS.split("function raceTab")[1].split("function setRaceTab")[0]
    assert "sessionStorage" in body and "if (!upcomingN) return \"history\"" in body


def test_c_targets_switch_label_is_visible():
    assert 'v3-tgl-t">C-race targets' in JS
    assert re.search(r"\.v3-tgl-labeled \{[^}]*white-space: nowrap", CSS)  # label never wraps or overlaps the switch


# ---- Layout -----------------------------------------------------------------------------------------------------
def test_layout_order_and_one_column_under_1000():
    body = JS.split("function renderSeason")[1].split("function renderPlanWarnings")[0]
    # #2358 board 24d: left column races + quality ladders, right column race detail + goal ladder
    assert body.index("renderPlanCard") < body.index("renderRaceList()") < body.index("renderQualityLadders()") < body.index("renderRaceDetail(sel)") < body.index('id="v3-goal-ladder"')
    assert "v3-v4-cols" in body
    mob = CSS[CSS.index("#2358 Season board 24d"):]
    assert "@media (max-width: 1024px)" in mob and "display: contents" in mob
    for sel, n in ((".v3-v4-races", 1), (".v3-v4-race-panel", 2), ("#v3-quality-ladders", 3), ("#v3-goal-ladder", 4)):
        assert re.search(re.escape(sel) + r" \{ order: %d; \}" % n, mob)  # races, race detail, quality ladders, goal ladder


def test_no_banned_phrases_in_app():
    for root in ("frontend", "backend"):
        for f in (REPO / root).rglob("*"):
            if f.suffix in (".js", ".py", ".html") and f.is_file() and "home-bundle" not in f.name:
                t = f.read_text(errors="ignore")
                assert "waiting for phase" not in t and "Not in the plan this week" not in t, f


# ---- Ladders ----------------------------------------------------------------------------------------------------
def test_ladder_status_variants_in_js():
    assert "✓ In plan \\u00b7" in JS or "In plan" in JS
    assert "+ Add to plan" in JS and "First in next draft" in JS and "data-lq-undo" in JS
    assert "Set as current step" in JS  # step popover kept


def test_add_popover_options_and_navigation():
    pop = JS.split("function addToPlanPopover")[1].split("function ladderWire")[0]
    assert "Next draft, first priority" in pop and "This week" in pop and "checked" in pop
    assert "disabled" in pop and "tw.reason" in pop and "tw.replaces" in pop
    assert "highlight=" in pop and "/api/plan/session-priority" in pop


def test_no_ladder_maths_in_js_added_code():
    pop = JS.split("function addToPlanPopover")[1].split("function ladderWire")[0]
    assert "Math." not in pop and "parseFloat" not in pop


# ---- Goal ladder ------------------------------------------------------------------------------------------------
def test_goal_ladder_vertical_list_with_pick_a_race():
    assert '<ol class="v3-gl-nodes">' in JS and "Pick a race" in JS and "data-gl-pick" in JS
    assert "flex-direction: column" in CSS.split(".v3-gl-nodes { list-style")[1][:200]


def test_board_nodes_carry_met_and_needs_race():
    from backend.services import goal_ladder as gl
    steps = [{"target_sec": 16200, "date": "2027-02-28", "race_id": "r1", "race_name": "Osaka", "state": "done", "met": 4, "of": 4,
              "status": [], "checkpoints": {}},
             {"target_sec": 14400, "date": None, "race_id": None, "race_name": None, "state": "current", "met": 0, "of": 0,
              "status": [], "checkpoints": {}}]
    payload = {"goal": {"type": "marathon", "marathon_target_sec": 14400, "target_sec": 14400, "bq": False}, "steps": steps,
               "estimate_marathon_sec": 16000, "current_index": 1}
    nodes = gl.board_view(payload, date(2026, 12, 23))["nodes"]
    assert nodes[1]["met"] is True and nodes[1]["needs_race"] is False
    assert nodes[2]["met"] is False and nodes[2]["needs_race"] is True


# ---- API --------------------------------------------------------------------------------------------------------
@pytest.fixture()
def env(monkeypatch):
    eng = make_engine()
    with Session(eng) as db:
        db.add(User(id=UID, name="t2336", is_active=True))
        db.commit()
    monkeypatch.setattr(v3_season, "engine", eng)
    monkeypatch.setattr(wd, "week_from_applied", lambda *a, **k: {"phase": "build", "training_tss": 400, "target_tss": 400})
    monkeypatch.setattr(wd, "plan_from_user", lambda *a, **k: {"weeks": []})
    app.dependency_overrides[resolve_user] = lambda: SimpleNamespace(id=UID, is_active=True, is_admin=False)
    yield TestClient(app), eng
    app.dependency_overrides.pop(resolve_user, None)


def test_options_endpoint_reports_this_week_and_changes_nothing(env):
    c, eng = env
    r = c.get("/api/plan/session-priority/options", params={"slot": "race_pace", "step": "R1", "week": "2026-12-21"})
    assert r.status_code == 200
    body = r.json()
    assert body["next_draft"]["available"] is True
    tw = body["this_week"]
    assert set(tw) >= {"available", "replaces", "reason", "week_start"}
    assert tw["available"] or tw["reason"]  # disabled always names the reason
    from backend.models import SessionPriority
    with Session(eng) as db:
        assert db.query(SessionPriority).count() == 0


def test_options_endpoint_rejects_bad_step(env):
    c, _ = env
    assert c.get("/api/plan/session-priority/options", params={"slot": "race_pace", "step": "T1"}).status_code == 422


def test_add_default_next_draft_then_undo(env):
    c, _ = env
    assert c.post("/api/plan/session-priority", json={"slot": "intervals", "step": "I3"}).json()["priority"]["step"] == "I3"
    assert c.delete("/api/plan/session-priority").json() == {"cleared": True}


def test_in_plan_status_carries_week_start():
    got = ls.plan_status(SimpleNamespace(rollback=lambda: None), None, WS, "threshold",
                         {"date": "2026-12-24", "date_label": "Thu 24", "state": "planned"}, None)
    assert got["status"] == "in_plan" and got["week_start"] == "2026-12-21"
