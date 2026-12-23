"""#2326: start-step matcher matches by work-rep structure (not name or exact distance); race pace from goal pace."""
from datetime import date
from types import SimpleNamespace as NS
from unittest.mock import patch

from backend.services import ladder_state as ls
from backend.services import run_derive

PREFS = {"ftp_w": 300, "threshold_hr": None, "threshold_pace_seconds_per_km": 300}


def _lap(sec, power, km=None):
    return NS(duration_seconds=sec, avg_power=power, avg_hr=None, distance_km=km, split_index=0)


def incline_session():
    """Wed 16 Dec: 8 x 2 min at hard power (incline 3%) with 1 min jogs, between easy warm-up / cool-down."""
    laps = [_lap(900, 180)]
    for _ in range(8):
        laps += [_lap(120, 340), _lap(60, 150)]
    return laps + [_lap(600, 170)]


def test_detects_time_based_incline_reps_without_distance():
    rep = ls.detect_work_reps(incline_session(), PREFS)
    assert rep["reps"] == 8 and rep["rep_seconds"] == 120 and rep["work_seconds"] == 960


def test_continuous_run_is_not_a_rep_session():
    assert ls.detect_work_reps([_lap(3600, 250)], PREFS) is None


def test_structure_slot_hard_short_reps_are_intervals():
    assert ls.structure_slot(ls.detect_work_reps(incline_session(), PREFS)) == "intervals"


def test_name_and_subtype_do_not_matter_matched_step_is_I2():
    ws = [NS(id=1, workout_date=date(2026, 12, 16), name="Treadmill", run_subtype=None, workout_type="run")]
    splits = incline_session()

    class Q:
        def __init__(self, rows): self.rows = rows
        def filter(self, *a, **k): return self
        def order_by(self, *a, **k): return self
        def first(self): return NS(**PREFS_ROW)
        def all(self): return self.rows

    PREFS_ROW = {"ftp_w": 300, "threshold_hr": None, "threshold_pace_seconds_per_km": 300}
    for i, sp in enumerate(splits):
        sp.workout_id, sp.split_index = 1, i

    class S:
        def query(self, model, *a):
            n = getattr(model, "__name__", "")
            return Q(ws if n == "Workout" else splits if n == "WorkoutSplit" else [])

    out = ls.starting_step_suggestion(S(), "u", date(2026, 12, 21))
    assert out["intervals"]["step"] == "I2"
    assert out["intervals"]["sessions"][0]["date"] == "2026-12-16"
    assert "8 × 2 min" in out["intervals"]["sessions"][0]["reps"]


def test_race_pace_uses_goal_pace_not_tempo_zone():
    # Osaka: goal 4:30 over 42.195 km = 384 s/km (6:24); band is +-5 s/km = 6:19-6:29
    th = {"threshold_pace": {"value": 300}, "cp": {"value": 300}}
    goal = {"pace_s_per_km": 384}
    w = ls._step_words("R1", th, None, goal)
    assert w["at"].startswith("6:19–6:29/km")
    tempo = ls._step_words("T2", th, None, goal)
    assert tempo["at"] != w["at"]


def test_run_derive_band_is_five_seconds():
    z = run_derive.zone_view("race_pace", {"thresholds": {"threshold_pace": {"value": 300}, "cp": {"value": 300}},
                                           "goal_pace": {"pace_s_per_km": 384}})
    assert z["pace"]["slow_s_per_km"] == 389 and z["pace"]["fast_s_per_km"] == 379


def test_panel_has_chip_description_and_next_planned_reason():
    from tests.test_2317__ladders_panel import _panel
    row = _panel("suggested")["ladders"][1]
    assert row["decision_chip"]["text"] == ""  # #2334: no 'waiting for phase' text
    assert row["description"] and row["title"] == "Intervals"
    assert row["next_planned"] is None and "not_planned_reason" not in row and row["plan"]["status"] == "none"


def test_decision_chip_from_step_rule_outcome():
    assert ls.decision_chip({"decision": "step up"}) == {"symbol": "↑", "text": "stepped up", "kind": "step_up"}
    assert ls.decision_chip({"decision": "step back"})["symbol"] == "↓"
    assert ls.decision_chip({"decision": "repeat"})["symbol"] == "="


def test_banner_lists_matched_sessions():
    from tests.test_2317__ladders_panel import _state, TH, _S
    sugg = {s: {"step": v["step"], "basis": "b", "sessions": [{"date": "2026-12-16", "name": "x", "reps": "8 × 2 min"}]}
            for s, v in _state("suggested").items()}
    with patch.object(ls, "ladder_overview", return_value=_state("suggested")), \
         patch("backend.services.athlete_profile.athlete_profile", return_value={"thresholds": TH, "zones": None}), \
         patch.object(ls, "starting_step_suggestion", return_value=sugg):
        b = ls.season_panel(_S(), "u", date(2026, 12, 21))["banner"]
    assert b["sessions"]["intervals"][0]["reps"] == "8 × 2 min"


def test_js_component_no_maths_and_board_parts():
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / "frontend/js/v3-season.js").read_text()
    seg = js[js.index("function lastLine"):js.index("function renderRaceList()")]
    for bad in ("Math.", " * ", " / "):
        assert bad not in seg
    for needle in ("Confirm all", "Adjust", "How steps move", "Set as current step", "NOW ·", "decision_chip", "next_planned"):
        assert needle in seg
