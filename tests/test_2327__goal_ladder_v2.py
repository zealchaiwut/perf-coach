"""#2327 Goal ladder v2 (board 21b): aim chip per user, milestone row + checkpoint view model from the owner."""
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from backend.services import goal_ladder as gl

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 22)


def _u(birth, cat):
    return SimpleNamespace(birth_date=birth, athlete_category=cat)


# AC2: two users with different ages and categories get different aims.
def test_bq_preview_differs_by_age_and_category():
    a = gl.bq_preview(None, _u(date(1983, 6, 1), "men"), 2031, None, TODAY)
    b = gl.bq_preview(None, _u(date(1978, 6, 1), "women"), 2031, None, TODAY)
    assert a["available"] and b["available"] and a["aim_sec"] != b["aim_sec"]
    assert a["aim_sec"] == a["standard_sec"] - a["margin_sec"]
    assert a["aim"] == gl.clock(a["aim_sec"]) and a["pace"].endswith("/km")
    assert a["margin_next"] == a["margin_sec"] + 30 and a["margin_prev"] == a["margin_sec"] - 30


def test_bq_preview_unavailable_without_profile():
    p = gl.bq_preview(None, _u(None, None), 2031, None, TODAY)
    assert p["available"] is False and "Settings" in p["error"]


def test_aim_matches_board_example():
    # M40-44 standard 3:05:00, margin 5:17 -> aim 2:59:43, about 4:16/km (board text says 4:15; the owner rounds pace, which the 4:30 → 6:24/km example needs)
    assert gl.clock(3 * 3600 + 5 * 60 - 317) == "2:59:43"
    assert gl.pace_text(3 * 3600 + 5 * 60 - 317, gl.MARATHON_KM) == "4:16/km"


def test_time_preview_steppers():
    t = gl.time_preview("3:59:00")
    assert t["valid"] and t["next"] == "4:00:00" and t["prev"] == "3:58:00" and t["pace"] == "5:40/km"
    assert gl.time_preview("abc")["valid"] is False


def _payload(met_row=False, weight=False):
    cp = gl.step_checkpoints(4 * 3600 - 1, est_sec=16500, ref_ctl=41.0, index=0, count=2, weight_goal_kg=70.0 if weight else None)
    live = {"half_equiv_sec": 7601, "ctl": 41.0, "longest_run_km": 25.0, "mp_km": None, "weight_kg": 72.0}
    rows = gl.checkpoint_status(cp, live)
    if met_row:
        rows[0]["met"], rows[0]["met_on"] = True, "2026-12-01"
    steps = [{"target_sec": 14399, "date": "2027-08-29", "race_name": "Sydney", "checkpoints": cp, "status": rows,
              "met": sum(r["met"] for r in rows), "of": len(rows), "state": "current"},
             {"target_sec": 10783, "date": None, "race_name": None, "checkpoints": cp, "status": [], "met": 0, "of": 0, "state": "future"}]
    return {"goal": {"type": "bq", "marathon_target_sec": 10783, "bq": {"x": 1}, "target_year": 2031},
            "estimate_marathon_sec": 16500, "steps": steps, "current_index": 0}


def test_board_view_milestones_and_checkpoints():
    b = gl.board_view(_payload(), TODAY)
    kinds = [n["kind"] for n in b["nodes"]]
    assert kinds == ["now", "current", "later"]
    assert b["nodes"][0]["pill"] == "4:35" and b["nodes"][1]["pill"] == "sub-4:00" and b["nodes"][2]["title"] == "BQ 2:59:43"
    assert b["nodes"][2]["sub"] == "Boston 2031"
    cur = b["current"]
    assert cur["title"] == "Sub-4:00 at Sydney · 29 Aug" and cur["met_text"].startswith("0 of 4")
    by_key = {c["key"]: c for c in cur["checkpoints"]}
    assert by_key["longest"]["status"]["text"] == "by Aug" and "weight" not in by_key
    assert by_key["mp"]["status"]["text"] == "not started" and by_key["mp"]["pct"] == 0
    assert all(0 <= c["pct"] <= 100 for c in cur["checkpoints"])


def test_met_checkpoint_shows_date_and_weight_only_when_goal_has_it():
    b = gl.board_view(_payload(met_row=True, weight=True), TODAY)
    c = {x["key"]: x for x in b["current"]["checkpoints"]}
    assert c["half"]["status"] == {"kind": "met", "text": "✓ met 1 Dec"} and c["half"]["pct"] == 100
    assert "weight" in c and b["current"]["met"] == 1


def test_board_none_without_goal():
    assert gl.board_view({"goal": None}, TODAY) is None


def test_js_has_no_ladder_maths_and_no_raw_form():
    js = (ROOT / "frontend/js/v3-season.js").read_text()
    a = js.index("Goal ladder v2 (board 21b)")
    seg = js[a:js.index("function loadLadders()")]
    assert "<form" not in seg and "Math." not in seg and "3600" not in seg and "split(\":\")" not in seg
    assert "/api/goal-ladder/preview" in seg
