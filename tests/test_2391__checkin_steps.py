"""#2391 — weekly check-in in three steps, one open at a time. Backend + static page contracts.
Database tests run in-process on a throwaway Postgres (never live HTTP)."""
import re
import uuid
from datetime import date
from pathlib import Path

import pytest

from backend.services import checkin_steps as cs
from backend.services import weekly_checkin as wc

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "frontend/pages/v2-weekly-check-in.html").read_text()
JS = (ROOT / "frontend/js/v2-weekly-check-in.js").read_text()


def ok(v, display=None):
    return wc.na_val(v, display=display)


SNAP = {
    "week_start": "2026-12-14", "week_end": "2026-12-20",
    "sessions_done": ok(3, "3 done · 1 planned"), "sessions_planned": ok(1),
    "week_tss": ok(287.4), "longest_run_seconds": ok(8416, "2:20:16"), "longest_run_target_seconds": ok(2100, "35 min"),
    "avg_7d_kg": ok(90.07, "90.1 kg"), "foot_blocks_done": ok(0), "runs_in_week": ok(3),
    "fuel_rehearsals_done": ok(0), "fuel_rehearsals_due": ok(2), "races": [{"name": "Bangsaen21"}],
}


def tile(tiles, key):
    return next(t for t in tiles if t["key"] == key)


def test_three_steps_named_in_order():
    assert [s["name"] for s in cs.STEPS] == ["Look back", "Three scores", "Next week"]
    assert [s["key"] for s in cs.SCORES] == ["feet", "bed_bucket", "motivation"]  # scores unchanged
    assert cs.SCORES[0]["hint"] == "0 fine · 3 pain or numbness"  # explanation now comes from the backend


def test_only_numbers_that_need_a_look_are_marked():
    tiles = cs.build_tiles(SNAP)
    assert [t["key"] for t in tiles if t["flag"]] == ["foot_work", "fuel"]
    assert tile(tiles, "load")["value"] == "287" and tile(tiles, "load")["unit"] == "TSS"
    assert tile(tiles, "weight")["value"] == "90.1"


def test_missing_numbers_are_never_flagged_or_zero():
    tiles = cs.build_tiles({"week_start": "2026-12-14", "week_end": "2026-12-20"})
    assert all(t["value"] is None and not t["flag"] for t in tiles)


def test_one_summary_sentence_from_backend():
    s = cs.build_summary(SNAP, cs.build_tiles(SNAP))
    assert s == "A race week: 287 TSS, with Bangsaen21. Foot work and fuel practice need a look."
    quiet = {**SNAP, "foot_blocks_done": ok(2), "fuel_rehearsals_done": ok(2), "races": []}
    assert cs.build_summary(quiet, cs.build_tiles(quiet)) == "287 TSS this week. Nothing needs a look."


def test_closed_step_lines_carry_the_result():
    st = cs.build_steps(SNAP, [], {"feet": 1, "bed_bucket": "3-4", "motivation": "ok"}, 3, False,
                        {"week_start": "2026-12-21", "week_end": "2026-12-27", "drafted": True})
    assert st["lines"]["1"] == "287 TSS · 2 things to look at"
    assert st["lines"]["2"] == "feet 1 · sleep 3–4 · motivation OK"
    assert st["lines"]["3"] == "Drafted 21–27 Dec"
    assert st["week_label"] == "Week 14 – 20 Dec · about 5 minutes"


def test_open_step_defaults_to_one_and_validates():
    assert cs.build_steps(SNAP, [], {}, None, False)["open"] == 1
    assert cs.build_steps(SNAP, [], {}, 2, False)["open"] == 2
    assert cs.clean_open_step("3") == 3
    for bad in (0, 4, "x", None):
        with pytest.raises(ValueError):
            cs.clean_open_step(bad)


def test_page_has_three_steps_and_no_four_step_leftovers():
    assert HTML.count('data-step="') == 3
    assert "Copy · talk · paste back" not in HTML + JS
    assert "Streak" not in JS and "step-4" not in JS


def test_one_main_button_at_a_time():
    # a main (primary) button is only ever rendered by the open step; closed and waiting cards have none
    assert "rv-btn--lime" not in JS
    closed = JS[JS.index("function closedCard"):JS.index("function waitingCard")]
    assert "rv-btn--primary" not in closed
    assert "rv-btn--primary" not in JS[JS.index("function segButtons"):JS.index("function stepsData")]  # toggles are rv-pick
    assert JS.count('data-go="') == 2 and "Finish and draft the week" in JS and "Discuss with AI first" in JS


def test_copy_and_paste_only_under_discuss():
    step3 = JS[JS.index("function renderNextWeek"):JS.index("function renderDiscuss")]
    assert "wci-copy" not in step3 and "wci-paste" not in step3
    assert "if (n === 3 && discuss && !done)" in JS


def test_finish_keeps_data_flow_and_remembers_step():
    assert "complete: true" in JS and "refine_ai" in JS and "open_step" in JS
    assert "/api/weekly-check-in/apply-paste" in JS and "/api/weekly-check-in/parse" in JS
    assert "Refine with AI" in JS and "Hours" in JS and "Soreness" in JS and "Focus" in JS


def test_no_maths_in_js_for_step_one():
    s1 = JS[JS.index("function renderTile"):JS.index("function renderStep2")]
    assert not re.search(r"Math\.|parseFloat|toFixed|\.reduce\(", s1)


def test_migration_adds_open_step_idempotently():
    mig = next((ROOT / "alembic/versions").glob("*_weekly_check_in_open_step.py")).read_text()
    assert 'column_exists("weekly_check_ins", "open_step")' in mig
    from backend.models import WeeklyCheckIn
    assert "open_step" in WeeklyCheckIn.__table__.c


# ── real Postgres, in-process ──
pg = pytest.importorskip("sqlalchemy")


@pytest.fixture()
def api():
    import os
    if not os.environ.get("DATABASE_URL", "").startswith("postgresql"):
        pytest.skip("needs the throwaway Postgres")
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.main import app
    from backend.models import User, WeeklyCheckIn
    from backend.auth import resolve_user  # noqa: F401
    import backend.main as m

    with Session(engine) as db:
        u = User(name=f"t2391-{uuid.uuid4().hex[:8]}", is_active=True)
        db.add(u)
        db.commit()
        db.refresh(u)
        uid = u.id
    dep = getattr(m, "resolve_user")
    app.dependency_overrides[dep] = lambda: u
    yield TestClient(app), uid
    app.dependency_overrides.pop(dep, None)
    with Session(engine) as db:
        db.query(WeeklyCheckIn).filter(WeeklyCheckIn.user_id == uid).delete()
        db.query(User).filter(User.id == uid).delete()
        db.commit()


def test_resume_at_step_two_after_leaving(api):
    c, _ = api
    first = c.get("/api/weekly-check-in").json()
    assert first["steps"]["open"] == 1 and len(first["steps"]["tiles"]) == 6
    r = c.patch("/api/weekly-check-in", json={"open_step": 2, "feet": 1})
    assert r.status_code == 200 and r.json()["steps"]["open"] == 2
    again = c.get("/api/weekly-check-in").json()  # coming back
    assert again["steps"]["open"] == 2
    assert again["steps"]["lines"]["2"].startswith("feet 1")


def test_open_step_out_of_range_is_422(api):
    c, _ = api
    assert c.patch("/api/weekly-check-in", json={"open_step": 4}).status_code == 422


def test_complete_marks_done_and_keeps_proposal_flow(api):
    c, _ = api
    r = c.patch("/api/weekly-check-in", json={"open_step": 3, "complete": True, "focus": "normal"})
    assert r.status_code == 200
    body = r.json()
    assert body["steps"]["completed"] is True
    assert "drafted" in body  # the existing draft result is still returned
