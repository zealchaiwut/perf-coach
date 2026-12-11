"""#2117 Strength editor opens wide, prefilled from the session or its plan.
Board: docs/revamp/mocks/v3/StrengthEditor.dc.html. In-process only."""
import re
from pathlib import Path

from backend.services.strength_editor_prefill import build_editor_prefill

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/js/v2-session-editor.js").read_text(encoding="utf-8")
CSS = (ROOT / "frontend/css/session-editor.css").read_text(encoding="utf-8")
DRAWER = (ROOT / "frontend/js/v2-session-drawer.js").read_text(encoding="utf-8")

PLAN = {"schema_version": 2, "kind": "strength", "target_rpe": 6, "sections": [
    {"type": "straight", "name": "Heavy", "exercises": [
        {"name": "Back squat", "sets": [{"reps": 5, "kg": 70, "done_reps": 5, "done_kg": 72}]}]}]}
LOGGED = {"schema_version": 2, "kind": "strength", "sections": [
    {"type": "straight", "name": "Mine", "exercises": [{"name": "Deadlift", "sets": [{"reps": 3, "done_reps": 3}]}]}]}
EMPTY = {"schema_version": 2, "kind": "strength", "sections": [
    {"type": "straight", "name": "Straight sets", "exercises": []}]}


def test_logged_with_sets_uses_its_own_json():
    r = build_editor_prefill(LOGGED, PLAN, duration_seconds=1740, session_effort=5, tss=12.4)
    assert r["source"] == "logged"
    assert r["session_v2"]["sections"][0]["name"] == "Mine"


def test_logged_without_sets_but_matched_uses_plan_with_done_empty():
    r = build_editor_prefill(EMPTY, PLAN, duration_seconds=1740, session_effort=5, tss=12)
    assert r["source"] == "plan"
    st = r["session_v2"]["sections"][0]["exercises"][0]["sets"][0]
    assert st["reps"] == 5 and st["kg"] == 70  # planned values kept as hints
    assert "done_reps" not in st and "done_kg" not in st
    assert PLAN["sections"][0]["exercises"][0]["sets"][0]["done_reps"] == 5  # input untouched


def test_never_blank_skeleton_when_plan_exists():
    for logged in (None, {}, EMPTY):
        assert build_editor_prefill(logged, PLAN, duration_seconds=None, session_effort=None, tss=None)["source"] == "plan"


def test_session_line_uses_real_values():
    r = build_editor_prefill(None, PLAN, duration_seconds=29 * 60, session_effort=5, tss=12.0)
    assert (r["minutes"], r["rpe"], r["tss"]) == (29, 5, 12)
    assert r["session_v2"]["target_rpe"] == 5


def test_no_plan_no_sets_is_empty():
    r = build_editor_prefill(None, None, duration_seconds=None, session_effort=None, tss=None)
    assert r["source"] == "empty" and r["minutes"] is None and r["tss"] is None


def test_wide_centred_sheet_css():
    assert "min(1120px" in CSS and "1180px" not in CSS
    assert "translate(-50%" in CSS
    assert re.search(r"max-width: 760px\) \{[^}]*se-drawer[^}]*width: 100vw", CSS)
    assert "minmax(0, 3fr) minmax(0, 2fr)" in CSS  # 60:40


def test_sheet_not_pinned_to_the_right_edge():
    show = JS.split("function showDrawer")[1].split("function close")[0]
    assert "style.right" not in show and "style.height" not in show


def test_logged_editor_reads_prefill_and_real_session_line():
    assert "editor_prefill" in JS and "real_values" in JS


def test_log_sets_opens_first_section():
    assert "focusSection: 0" in DRAWER and "focusSection" in JS


def test_endpoint_returns_editor_prefill():
    main = (ROOT / "backend/main.py").read_text(encoding="utf-8")
    assert 'data["editor_prefill"]' in main
