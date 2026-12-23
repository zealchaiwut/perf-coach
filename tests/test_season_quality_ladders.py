"""#2283: Quality ladders panel data on the season overview (Threshold, Intervals, Race pace)."""
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend.services import ladder_state as ls

REPO = Path(__file__).resolve().parents[1]
JS = (REPO / "frontend/js/v3-season.js").read_text()
OV = (REPO / "backend/services/season_overview.py").read_text()


class _Q:
    def __init__(self, rows): self.rows = rows
    def filter(self, *a, **k): return self
    def order_by(self, *a, **k): return self
    def limit(self, *a, **k): return self
    def all(self): return self.rows


class _S:
    def __init__(self, rows): self.rows = rows
    def query(self, *a): return _Q(self.rows)


def _w(d, ex, rpe=8):
    return SimpleNamespace(workout_date=d, execution=ex, session_effort=rpe, name="Intervals 8 × 2 min incline 3%")


STATE = {"threshold": {"slot": "threshold", "step": "T3", "source": "suggested"},
         "intervals": {"slot": "intervals", "step": "I3", "source": "auto"},
         "race_pace": {"slot": "race_pace", "step": "R1", "source": "suggested"}}


def _panel(rows):
    prof = {"thresholds": {"threshold_pace": {"value": 300}, "cp": {"value": 300}}, "zones": None}
    with patch.object(ls, "ladder_overview", return_value=STATE), \
         patch("backend.services.athlete_profile.athlete_profile", return_value=prof), \
         patch.object(ls, "starting_step_suggestion", return_value={k: {"step": "x", "basis": "b"} for k in ls.LADDER_SLOTS}):
        return ls.season_panel(_S(rows), "u", date(2026, 12, 21))


def test_three_ladders_with_done_current_next():
    p = _panel([])
    assert [l["slot"] for l in p["ladders"]] == ["threshold", "intervals", "race_pace"]
    t = p["ladders"][0]
    assert [s["status"] for s in t["steps"]][:4] == ["done", "done", "current", "next"]
    assert t["current"] == "T3" and t["next"] == "T4" and len(t["steps"]) == 7
    assert p["ladders"][2]["steps"][0]["status"] == "current"
    assert p["ladders"][0]["last"] is None


def test_last_session_line_and_outcome_from_step_rule():
    ex = {"slot": "intervals", "step": "I2", "reps_total": 8, "reps_on_target": 7,
          "execution_pct": 88, "work_done_pct": 100, "rpe": 8, "planned_rpe": 8}
    p = _panel([_w(date(2026, 12, 16), ex)])
    last = p["ladders"][1]["last"]
    assert last["date_label"] == "Wed 16 Dec" and last["step"] == "I2"
    assert (last["reps_on_target"], last["reps_total"]) == (7, 8)
    assert last["rpe_vs_plan"] == "=" and last["outcome"] == "stepped up"
    assert p["ladders"][0]["last"] is None
    assert "Step up" in p["rules"]


def test_overview_and_js_wired():
    assert '"quality_ladders"' in OV and "season_panel" in OV
    assert "renderQualityLadders" in JS and "v3-quality-ladders" in JS
    assert "renderRaceDetail(sel)" in JS and "renderQualityLadders()" in JS  # #2336: ladders sit under races, beside the goal ladder
