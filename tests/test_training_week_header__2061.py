"""#2061 Training > Week: real names on done cards, draft strip, header numbers."""
from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from backend.services.week_view import build_week_view

ROOT = Path(__file__).resolve().parents[1]
SC = (ROOT / "frontend/js/lib/session-card.js").read_text(encoding="utf-8")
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


def _item(row, w, today, pick):
    """The card build_week_view emits for ``row`` (+ matched workout ``w``)."""
    wk = [w] if w is not None else []
    v = build_week_view([row], wk, date(2026, 11, 30), today)
    items = [i for d in v["days"] for i in d["items"]]
    return next(i for i in items if pick(i))


def _wk(wid, name, tss, **kw):
    base = dict(id=wid, name=name, tss=tss, workout_type="run", run_subtype=None, workout_date=date(2026, 12, 1),
                start_time=None, distance_km=None, duration_seconds=None, strava_activity_pk=None,
                stryd_activity_pk=None, source=None, remarks=None, zone2_minutes=None)
    base.update(kw)
    return SimpleNamespace(**base)


def test_done_card_uses_real_name_and_tss_with_plan_in_small_text():
    wid = uuid.uuid4()
    w = _wk(wid, "Morning Workout", 35.0, workout_type="strength")
    it = _item(_row(matched_workout_id=wid, status="done"), w, date(2026, 12, 6), lambda i: i["workout_id"])
    assert it["name"] == "Morning Workout"
    assert it["logged_tss"] == 35.0
    assert it["plan_name"] == "Strength A · lower"
    assert it["replaced"] is False


def test_swapped_card_flagged_replaced():
    wid = uuid.uuid4()
    w = _wk(wid, "Easy run", 40.0)
    it = _item(_row(session_type="run", name="Long run 20 km", matched_workout_id=wid, match_swapped=True), w, date(2026, 12, 6), lambda i: i["workout_id"])
    assert it["replaced"] is True and it["plan_name"] == "Long run 20 km"


def test_skipped_item_carries_reason():
    it = _item(_row(status="skipped", skip_reason="sick"), None, date(2026, 12, 6), lambda i: i["planned_id"])
    assert it["status"] == "skipped" and it["skip_reason"] == "sick"


def test_header_reads_done_of_target_and_still_planned():
    # #2100: four numbers Done / Still ahead / Race / Week target in the board header.
    board = (ROOT / "frontend/js/v2-plan-week-board.js").read_text(encoding="utf-8")
    for label in ("Done", "Still ahead", "Race", "Week target"):
        assert label in board


def test_old_rail_cards_removed():
    assert "Rules in play" not in PLAN
    assert "IMPORTED" not in PLAN
    assert "Coach week</span>" not in PLAN


def test_draft_strip_and_drag_accept():
    # #2079 superseded the strip: drafts are dotted cards on the board.
    assert "Suggested by the plan" not in BOARD
    assert "Keep all drafts" in BOARD and "Discard drafts" in BOARD
    assert "'sc sc--' + st" in SC and 'draggable="true"' in SC
    assert "function applyMove" in BOARD and "planned_date: targetDate" in BOARD


def test_done_card_subtext_and_coach_tag():
    assert "'planned: '" in SC and "'instead of '" in SC
    assert "Coach" in SC and "Re-import coach week" in BOARD


def test_next_week_preview_drafted_label_and_tss():
    # #2100: next week is read-only dashed cards + "Drafted from the phase" copy, with ~TSS per day.
    assert "Drafted from the phase" in BOARD and "' TSS</span>'" in BOARD and "wk-mc--dr" in BOARD


def test_skipped_declared_before_use__2061():
    """AC: skipped cards are their own state; the board maps status -> state before drag use."""
    src = BOARD
    decl = src.index("state === 'skipped'")
    assert decl < src.index("draggable: state ===")
    assert "sc--skipped" in (ROOT / "frontend/css/v3.css").read_text() or "sc-chip--skipped" in SC
