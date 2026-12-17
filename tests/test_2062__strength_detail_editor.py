"""#2062 — strength session detail + form editor.

Acceptance anchors:
  AC1  2 exercises × 3 sets → detail shows them, Strength axis counts it,
       Status strength anchors get a best e1RM.
  AC2  Same structure opens in the phone Gym tab (shared canonical sets shape).
  Scope: tiles/volume, superset grouping, e1RM + change vs last, last-3 loads,
         fitness signal block, notes→exercises backfill, form editor (no raw
         JSON by default), Advanced toggle, live TSS preview, dates as 1 Dec 2026.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from backend.services import axis_strength as ax
from backend.services import strength_detail as sd
from backend.services.session_exercises import normalize_exercises, format_exercises

REPO = Path(__file__).resolve().parents[1]
JS = (REPO / "frontend/js/v2-strength-drawer.js").read_text(encoding="utf-8")
CSS = (REPO / "frontend/css/revamp.css").read_text(encoding="utf-8")

TWO_BY_THREE = [
    {"name": "Deadlift", "sets": [{"kg": 100, "reps": 5}] * 3},
    {"name": "Back squat", "sets": [{"kg": 80, "reps": 8}] * 3},
]


# ── AC1: same canonical shape the editor posts is read by the strength axis ──
def test_editor_payload_is_accepted_by_validator():
    canon, errors = normalize_exercises(TWO_BY_THREE)
    assert errors == []
    assert [e["name"] for e in canon] == ["Deadlift", "Back squat"]
    assert all(len(e["sets"]) == 3 for e in canon)


def test_rest_seconds_roundtrip_and_validation():
    ok, errors = normalize_exercises([{"name": "Squat", "sets": [{"kg": 60, "reps": 5, "rest": 90}]}])
    assert errors == [] and ok[0]["sets"][0]["rest"] == 90
    assert '"rest": 90' in format_exercises(ok)
    _, bad = normalize_exercises([{"name": "Squat", "sets": [{"kg": 60, "reps": 5, "rest": -1}]}])
    assert bad and "rest" in bad[0]["message"]


def test_strength_axis_reads_editor_kg_key():
    # The editor saves {"kg", "reps"}; the axis previously only knew weight/weight_kg.
    e = ax.best_set_e1rm([{"kg": 100, "reps": 5}])
    assert round(e, 1) == round(100 * (1 + 5 / 30), 1)


def test_status_anchor_gets_best_e1rm_from_editor_sets():
    anchors = [dict(a) for a in ax.DEFAULT_ANCHOR_LIFTS]
    rows = [
        {"workout_date": date(2026, 12, 1), "name": "Single-leg deadlift",
         "sets_json": json.dumps([{"kg": 100, "reps": 5}] * 3), "weight_kg": None, "reps": None},
    ]
    out = ax.compute_strength(rows, anchors, 75.0, date(2026, 12, 6))
    dl = [a for a in out["anchors"] if a["best_e1rm_kg"] is not None]
    assert dl, "a logged 3×5 deadlift must give an anchor a best e1RM"
    assert out["score"] is not None


def test_session_counts_toward_strength_axis():
    w = SimpleNamespace(id="w1", workout_type="strength", workout_date=date(2026, 12, 1), user_id=None)
    anchor_session = [
        {"name": "Single-leg deadlift", "sets": [{"kg": 24, "reps": 8}] * 3},
        {"name": "Calf raise", "sets": [{"kg": 40, "reps": 12}] * 3},
    ]
    status, delta, reason = ax.session_contribution(
        w, date(2026, 12, 6), exercises=anchor_session, prior_rows=[],
        anchors=[dict(a) for a in ax.DEFAULT_ANCHOR_LIFTS], trend_mass_kg=75.0,
    )
    assert status in ("first", "raised", "counted")


# ── Detail read model ────────────────────────────────────────────────────────
def test_volume_kg_lifted():
    # 3×5×100 + 3×8×80 = 1500 + 1920
    assert sd.total_volume_kg(TWO_BY_THREE) == 3420


def test_warmup_sets_excluded_from_volume():
    ex = [{"name": "Squat", "sets": [{"kg": 40, "reps": 10, "type": "warmup"}, {"kg": 100, "reps": 5}]}]
    assert sd.total_volume_kg(ex) == 500


def test_cards_show_sets_reps_load_and_e1rm():
    groups = sd.build_exercise_cards(TWO_BY_THREE, {})
    first = groups[0]["exercises"][0]
    assert first["summary"] == "3 × 5 × 100 kg"
    assert first["best_e1rm_kg"] == round(100 * (1 + 5 / 30), 1)
    assert first["change_vs_last_kg"] is None  # no previous session


def test_change_vs_last_time():
    prior = {"deadlift": [{"date": "2026-11-24", "e1rm": 110.0, "top_kg": 95}]}
    groups = sd.build_exercise_cards(TWO_BY_THREE[:1], prior)
    c = groups[0]["exercises"][0]
    assert c["change_vs_last_kg"] == round(100 * (1 + 5 / 30) - 110.0, 1)
    assert c["last_loads_kg"] == [95]


def test_supersets_group_contiguous_exercises():
    ex = [
        {"name": "Bench press", "sets": [{"kg": 60, "reps": 8}], "section_id": 1, "section_format": "superset", "pair_label": "A1"},
        {"name": "Row", "sets": [{"kg": 50, "reps": 8}], "section_id": 1, "section_format": "superset", "pair_label": "A2"},
        {"name": "Squat", "sets": [{"kg": 90, "reps": 5}]},
    ]
    groups = sd.build_exercise_cards(ex, {})
    assert [g["superset"] for g in groups] == [True, False]
    assert [c["name"] for c in groups[0]["exercises"]] == ["Bench press", "Row"]


def test_fitness_signal_strength_first_with_not_affected_line():
    rows = [{"axis": "strength", "status": "raised", "reason": "Deadlift 3 × 5 at 100 kg raised the score.", "score": 40}]
    sig = sd.fitness_signal_block(rows)
    assert sig["counted"] is True and "Deadlift" in sig["reason"]
    assert sig["not_affected_line"] == "Not affected: Endurance, Speed, Economy, Mobility, Power/wt, Durability"


def test_fitness_signal_not_counted_explains_why():
    sig = sd.fitness_signal_block([{"axis": "strength", "status": "not_counted", "reason": "No logged lifts matching your anchors."}])
    assert sig["counted"] is False and sig["reason"]


# ── Backfill ────────────────────────────────────────────────────────────────
def test_notes_backfill_names_lifts():
    assert sd.exercises_from_notes("Strength (Lower: DL, Box jump)") == ["Deadlift", "Box jump"]
    assert sd.exercises_from_notes("") == []
    assert sd.exercises_from_notes(None) == []


def test_backfill_is_suggestion_only_never_written():
    import inspect
    src = inspect.getsource(sd.exercises_from_notes)
    assert "session" not in src and "commit" not in src


# ── Frontend contract (static) ──────────────────────────────────────────────
def test_detail_has_four_tiles_and_sections():
    # #2102: the view-mode tiles/sections moved into the one session drawer.
    view = (REPO / "frontend/js/lib/session-drawer-view.js").read_text()
    # #2104: the five tiles come from strength_sections.build_tiles; the view renders them.
    assert "strengthTiles" in view
    tiles = (REPO / "backend/services/strength_sections.py").read_text()
    for label in ('"Time"', '"Volume"', '"Sets"', '"RPE"', '"TSS"'):
        assert label in tiles
    assert "Not affected" in (REPO / "backend/services/strength_detail.py").read_text()
    assert "lastThree" in view and "Last 3 times · " in (REPO / "backend/services/strength_sections.py").read_text() and "Turn notes into exercises" in JS


def test_editor_is_a_form_with_json_behind_advanced():
    assert "<summary>Advanced</summary>" in JS
    assert 'type="date"' not in JS  # no browser mm/dd/yyyy control
    assert "Duplicate last set" in JS and "Add set" in JS
    assert "Rest s" in JS and "Reps" in JS
    assert 'id="v2-str-rpe"' in JS and "<select" in JS
    assert "/api/exercises/library-search" in JS
    assert "Group" in JS and "draggable" in JS
    assert "/api/sessions/dry-run" in JS  # live TSS preview
    assert "'Saved'" in JS  # toast


def test_editor_no_raw_valid_invalid_status_or_disabled_by_default():
    assert "'Invalid'" not in JS and "Invalid'" not in JS.replace("isn’t valid", "")
    assert "canSave" in JS and "markDirty" in JS


def test_dates_render_as_d_mon_yyyy():
    assert "MONTHS[+p[1] - 1]" in JS


def test_save_flows_still_wired_for_log_it_late():
    assert "planned_id" in JS and "/api/planned-sessions/" in JS and "/match" in JS
    assert "v2-strength-editor-mode" in JS


def test_skeleton_not_loading_text():
    assert "skeleton()" in JS and "Loading…" not in JS.replace("Fitness replay pending…", "")


def test_styles_present():
    assert ".v3-str-tile" in CSS and ".v3-str-set" in CSS
