"""#2088 — Status strength anchors: editable kg target synced with factor, score, log-a-lift."""
from datetime import date
from pathlib import Path

from backend.services import axis_strength as ax

REPO = Path(__file__).resolve().parents[1]
PERF = (REPO / "frontend/js/v2-performance.js").read_text(encoding="utf-8")
LOG = (REPO / "frontend/js/v2-training-log.js").read_text(encoding="utf-8")


def test_kg_target_89_gives_factor_067():
    # AC1: 60 kg at 89 kg body weight -> factor shows 0.67
    factor = round(60 / 89, 4)
    assert f"{factor:.2f}" == "0.67"
    out = ax.normalize_anchor_lifts([{"label": "Single-leg deadlift", "key": "single_leg_deadlift",
                                      "target_factor": factor, "match": ["sldl"]}])
    assert out[0]["target_factor"] == factor
    assert out[0]["default_factor"] == 0.2  # Reset target (#2219)


def test_best_e1rm_and_score_after_3x8_at_40():
    # AC2: 3 x 8 at 40 kg -> best e1RM 40*(1+8/30)=50.67; score vs 0.65*89 target
    anchors = ax.normalize_anchor_lifts([{"label": "Single-leg deadlift", "key": "sldl", "target_factor": 0.65, "match": ["single-leg deadlift"]}])
    sessions = [{"workout_date": date(2026, 12, 9), "name": "Single-leg deadlift",
                 "sets_json": [{"kg": 40, "reps": 8}] * 3}]
    out = ax.compute_strength(sessions, anchors, 89.0, date(2026, 12, 9))
    a = out["anchors"][0]
    assert a["best_e1rm_kg"] == 50.67
    assert out["score"] == round(50.67 / (0.65 * 89) * 100)


def test_new_target_feeds_score_immediately():
    anchors = [{"key": "k", "label": "L", "target_factor": 1.0, "match": ["l"]}]
    s = [{"workout_date": date(2026, 12, 9), "name": "L", "sets_json": [{"kg": 30, "reps": 0.0001}]}]
    hi = ax.compute_strength(s, anchors, 80.0, date(2026, 12, 9))["score"]
    lo = ax.compute_strength(s, [{**anchors[0], "target_factor": 0.5}], 80.0, date(2026, 12, 9))["score"]
    assert lo > hi


def test_frontend_row_contract():
    assert "Best lift in the last 45 days against a target from your body weight" in PERF  # #2390 wording
    assert "not logged yet" in PERF
    assert 'type="number"' in PERF and "data-anchor-kg" in PERF
    assert "data-anchor-edit" in PERF  # target editing is behind a small Edit
    assert 'ev.key === "Enter"' in PERF
    assert "data-anchor-reset" in PERF and "data-anchor-remove" in PERF and "data-anchor-add" in PERF
    assert "/api/exercises/library-search" in PERF


def test_log_a_lift_prefills_lift_and_today():
    assert "get('lift')" in LOG
    assert "exercises_json: [{ name: openLift" in LOG
    assert "todayISO()" in LOG
