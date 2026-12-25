"""#2219 — per-exercise anchor ratios, laterality and personal-best basis."""
from datetime import date
from pathlib import Path

from backend.services import axis_strength as s

AS_OF = date(2026, 12, 16)
MASS = 89.8


def _anchors():
    return s.normalize_anchor_lifts(None)


def _row(name, kg, reps, d=date(2026, 12, 10)):
    return {"workout_date": d, "name": name, "weight_kg": kg, "reps": reps}


def test_defaults_carry_basis_and_laterality():
    a = {x["key"]: x for x in _anchors()}
    assert a["single_leg_deadlift"]["basis"] == "body_weight"
    assert a["single_leg_deadlift"]["laterality"] == "per_side"
    assert a["calf_raise"]["basis"] == "personal_best"


def test_single_leg_target_reachable_for_13kg_lifter():
    out = s.compute_strength([_row("Single leg deadlift", 9, 12)], _anchors(), MASS, AS_OF)
    d = {x["key"]: x for x in out["anchors"]}["single_leg_deadlift"]
    assert d["target_kg"] < 25  # was 58.4
    assert d["ratio"] > 0.5
    assert "body weight" in d["basis_label"] and "per side" in d["basis_label"]


def test_calf_raise_uses_personal_best_basis_and_says_so():
    out = s.compute_strength([_row("Calf raise", 40, 10)], _anchors(), MASS, AS_OF)
    d = {x["key"]: x for x in out["anchors"]}["calf_raise"]
    assert d["target_kg"] != round(1.2 * MASS, 1)
    assert "best of the last 90 days" in d["basis_label"]
    assert d["ratio"] is not None


def test_strength_score_moves_vs_legacy_ratios():
    rows = [_row("Single leg deadlift", 9, 12), _row("Calf raise", 40, 10)]
    new = s.compute_strength(rows, _anchors(), MASS, AS_OF)["score"]
    legacy = [{**a, "basis": "body_weight", "target_factor": f}
              for a, f in zip(_anchors(), (0.6, 1.2))]
    old = s.compute_strength(rows, legacy, MASS, AS_OF)["score"]
    assert new > old


def test_legacy_stored_defaults_migrate_but_custom_kept():
    raw = [{"key": "single_leg_deadlift", "label": "Single-leg deadlift", "target_factor": 0.6, "match": ["sldl"]},
           {"key": "calf_raise", "label": "Calf raise", "target_factor": 1.5, "match": ["calf raise"]}]
    out = {a["key"]: a for a in s.normalize_anchor_lifts(raw)}
    assert out["single_leg_deadlift"]["target_factor"] == 0.2
    assert out["calf_raise"]["target_factor"] == 1.5  # user-edited, untouched


def test_anchors_view_and_axis_agree(monkeypatch):
    anchors = _anchors()
    rows = [_row("Single leg deadlift", 9, 12)]
    monkeypatch.setattr(s, "get_anchor_lifts", lambda *a: anchors)
    monkeypatch.setattr(s, "fetch_trend_mass", lambda *a: (MASS, 0))
    monkeypatch.setattr(s, "fetch_lift_rows", lambda *a: rows)
    assert s.get_anchors_view(None, None, AS_OF)["score"] == s.get_strength(None, None, AS_OF)["score"]


def test_anchor_row_css_wraps_and_js_has_no_space_collision():
    css = Path("frontend/css/revamp.css").read_text()
    assert ".rv-anchor-best { display: inline-flex; flex-wrap: wrap" in css
    js = Path("frontend/js/v2-performance.js").read_text()
    assert "rv-anchor-note" in js  # #2390: basis line replaced by best/target note


def test_calc_doc_documents_every_default_anchor():
    doc = Path("docs/calculations/strength-anchors.md").read_text()
    for a in s.DEFAULT_ANCHOR_LIFTS:
        assert a["label"] in doc
