"""Issue #2079 — drafts live on the week board as dotted cards."""
import pathlib
import re
import uuid
from datetime import date
from types import SimpleNamespace

from backend.services.revamp_week_board import draft_allowed

ROOT = pathlib.Path(__file__).resolve().parent.parent
BOARD = (ROOT / "frontend/js/v2-plan-week-board.js").read_text()
PLAN = (ROOT / "frontend/js/v2-training-plan.js").read_text()
CSS = (ROOT / "frontend/css/revamp.css").read_text()
MAIN = (ROOT / "backend/main.py").read_text()
SVC = (ROOT / "backend/services/revamp_week_board.py").read_text()
TODAY = date(2026, 12, 9)


def _row(d, st="run", structure=None):
    return SimpleNamespace(planned_date=d, session_type=st, structure=structure)


def test_no_suggested_strip():
    assert "Suggested by the plan" not in BOARD
    assert "v3-draft-strip" not in BOARD


def test_past_drafts_dropped():
    assert not draft_allowed(_row(date(2026, 12, 8)), TODAY)
    assert draft_allowed(_row(date(2026, 12, 9)), TODAY)
    assert draft_allowed(_row(date(2026, 12, 10)), TODAY)


def test_rest_and_race_never_drafts():
    assert not draft_allowed(_row(date(2026, 12, 10), "rest"), TODAY)
    assert not draft_allowed(_row(date(2026, 12, 13), "run", {"race": {"priority": "A"}}), TODAY)
    assert not draft_allowed(_row(date(2026, 12, 13), "run", {"run_subtype": "race"}), TODAY)


def test_empty_days_show_no_rest_text():
    assert "Rest day</div>" not in BOARD
    assert ">Rest day<" not in BOARD


def test_race_card_from_season_in_board():
    assert "_season_race_items" in SVC and '"kind": "race"' in SVC


def test_draft_card_ui():
    assert "v3-draft-tag" in BOARD and ">Draft<" in BOARD
    assert "data-draft-discard-one" in BOARD and "data-draft-accept" in BOARD
    assert "Keep all drafts" in BOARD and "Discard drafts" in BOARD
    assert "dotted" in CSS.split(".v3-draft-card {")[1][:80]
    assert "@media (hover: none)" in CSS


def test_drag_draft_moves_without_accepting():
    body = BOARD.split("function moveDraftToDay")[1].split("function bindDnD")[0]
    assert "/api/planned-sessions/" in body and "PATCH" in body
    assert "/accept" not in body


def test_editing_draft_turns_planned():
    assert "accept_draft_row(row)" in MAIN.split("def patch_planned_session")[1].split("def delete_planned")[0] \
        or "accept_draft_row(row)" in MAIN.split("def patch_planned_session")[1][:4000]


def test_target_bar_has_hatched_drafts():
    assert "rv-plan-load-bar__drafts" in PLAN and "draft_tss" in PLAN


def test_next_week_keeps_drafted_tag():
    assert "<span class=\"rv-chip\">Drafted</span>" in BOARD
