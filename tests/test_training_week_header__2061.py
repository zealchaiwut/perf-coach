"""#2061 Training > Week: real names on done cards, draft strip, header numbers."""
from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from backend.services.revamp_week_board import _planned_board_item

ROOT = Path(__file__).resolve().parents[1]
BOARD = (ROOT / "frontend/js/v2-plan-week-board.js").read_text(encoding="utf-8")
PLAN = (ROOT / "frontend/js/v2-training-plan.js").read_text(encoding="utf-8")


def _row(**kw):
    base = dict(
        id=uuid.uuid4(), planned_date=date(2026, 12, 1), session_type="strength",
        name="Strength A · lower", structure=None, notes=None, plan_source="user",
        status="planned", matched_workout_id=None, skip_reason=None, match_swapped=False, user_id=uuid.uuid4(),
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_done_card_uses_real_name_and_tss_with_plan_in_small_text():
    wid = uuid.uuid4()
    w = SimpleNamespace(id=wid, name="Morning Workout", tss=35.0)
    it = _planned_board_item(None, _row(matched_workout_id=wid, status="done"), date(2026, 12, 6), w)
    assert it["name"] == "Morning Workout"
    assert it["logged_tss"] == 35.0
    assert it["plan_name"] == "Strength A · lower"
    assert it["replaced"] is False


def test_swapped_card_flagged_replaced():
    wid = uuid.uuid4()
    w = SimpleNamespace(id=wid, name="Easy run", tss=40.0)
    it = _planned_board_item(None, _row(session_type="run", name="Long run 20 km", matched_workout_id=wid, match_swapped=True), date(2026, 12, 6), w)
    assert it["replaced"] is True and it["plan_name"] == "Long run 20 km"


def test_skipped_item_carries_reason():
    it = _planned_board_item(None, _row(status="skipped", skip_reason="sick"), date(2026, 12, 6), None)
    assert it["status"] == "skipped" and it["skip_reason"] == "sick"


def test_header_reads_done_of_target_and_still_planned():
    assert "</b> of '" in PLAN and "still planned" in PLAN
    assert "Done <b" in PLAN


def test_old_rail_cards_removed():
    assert "Rules in play" not in PLAN
    assert "IMPORTED" not in PLAN
    assert "Coach week</span>" not in PLAN


def test_draft_strip_and_drag_accept():
    # #2079 superseded the strip: drafts are dotted cards on the board.
    assert "Suggested by the plan" not in BOARD
    assert "Keep all drafts" in BOARD and "Discard drafts" in BOARD
    assert "v3-draft-card" in BOARD and 'draggable="true"' in BOARD
    assert "moveDraftToDay" in BOARD and "planned_date: date" in BOARD


def test_done_card_subtext_and_coach_tag():
    assert "'planned: '" in BOARD and "'replaced '" in BOARD
    assert "v3-coach-tag" in BOARD and "Re-import coach week" in BOARD


def test_next_week_preview_drafted_label_and_tss():
    assert "Drafted</span>" in BOARD and "' TSS</span>'" in BOARD


def test_skipped_declared_before_use__2061():
    """AC: skipped cards are greyed — `skipped` must be assigned before cls/drag use it."""
    import pathlib, re
    src = pathlib.Path("frontend/js/v2-plan-week-board.js").read_text()
    decl = src.index("var skipped = item.status === 'skipped'")
    assert decl < src.index("(skipped ? ' rv-sess--skipped'")
    assert decl < src.index("locked || done || skipped ?")
