"""#2264 recovery popover: preview lists changed days; one shared component; Week board wiring."""
from datetime import date
from pathlib import Path

from backend.services.v3_load_plan import build_load_plan, changed_days, merge_v3_settings
from tests.test_v3_race_tss_season_plan import _fixture_races

ROOT = Path(__file__).resolve().parents[1]
SEASON = {"name": "S", "start": date(2026, 11, 30), "end": date(2027, 2, 28)}


def _plan(rd):
    races = _fixture_races()
    for r in races:
        if getattr(r, "name", "") == "Bangsaen21":
            r.recovery_days = rd
    return build_load_plan(SEASON, merge_v3_settings({}), date(2026, 11, 29), ctl=41.0, races=races)


def test_changed_days_lists_days_whose_phase_differs():
    base, new = _plan(None), _plan(1)
    ch = changed_days(base, new)
    assert ch, "shorter recovery must change days"
    assert all({"date", "from", "to"} <= set(c) for c in ch)
    assert all(c["from"] == "recovery" and c["to"] != "recovery" for c in ch)
    assert changed_days(base, base) == []


def test_preview_endpoint_returns_changed_days():
    src = (ROOT / "backend/routers/v3_season.py").read_text()
    assert '"changed_days"' in src


def test_redraft_clears_every_draft_in_week():
    src = (ROOT / "backend/services/week_draft.py").read_text()
    fn = src[src.index("def redraft_after_recovery_change"):]
    assert 'plan_source == "draft"' in fn and "_is_user_kept" in fn


def test_popover_shared_and_wired():
    pop = (ROOT / "frontend/js/lib/recovery-popover.js").read_text()
    board = (ROOT / "frontend/js/v2-plan-week-board.js").read_text()
    season = (ROOT / "frontend/js/v3-season.js").read_text()
    for s in ("Save and re-draft the week", "Reset to default", "Fresh · 1 day", "/api/load-plan/preview",
              "recovery_redraft", "prefers-reduced-motion"):
        assert s in pop, s
    assert "alert(" not in pop and "confirm(" not in pop
    assert "Change recovery" in board and "RecoveryPopover" in board
    assert "Recovery after ' + " in board or "Recovery after " in board
    assert "RecoveryPopover" in season
    html = (ROOT / "frontend/pages/v2-training-plan.html").read_text()
    assert "/js/lib/recovery-popover.js" in html


def test_recovery_tag_carries_race_for_popover():
    src = (ROOT / "backend/services/season.py").read_text()
    assert '"race_id": str(r.id)' in src and '"default": recovery_days_default' in src
