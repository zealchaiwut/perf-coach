"""#2080 — draft TSS: no race subtraction, runs never 0."""
from datetime import date
from types import SimpleNamespace

from backend.services.week_draft import draft_week, run_tss as _run_tss, EASY_DROPPED_NOTE

WS = date(2026, 12, 7)


def _race(pri, d):
    return SimpleNamespace(race_date=d, priority=pri, name="Adda", status_estimate_sec=None,
                           planned_rpe=6, distance_km=10)


def _fake_est(monkeypatch, tss=121):
    monkeypatch.setattr("backend.services.week_draft.estimate_race_tss",
                        lambda r, e, session=None: {"tss": tss})


def _runs(specs):
    return [s for s in specs if s["session_type"] == "run" and not (s["structure"] or {}).get("race")]


def test_c_race_not_subtracted_runs_nonzero(monkeypatch):
    _fake_est(monkeypatch)
    notes = []
    specs = draft_week(WS, phase="build", training_tss=193, races=[_race("C", date(2026, 12, 13))],
                       notes_out=notes)
    runs = _runs(specs)
    assert runs and all(s["estimated_tss"] > 0 for s in runs)
    total = sum(s["estimated_tss"] for s in specs if not (s["structure"] or {}).get("race"))
    assert 193 * 0.9 - 1 <= total <= 193 * 1.1 + 1
    iv = next(s for s in runs if s["structure"]["run_subtype"] == "interval")
    ez = next(s for s in runs if s["structure"]["run_subtype"] == "easy")
    # #2271: quality is a ladder rung priced from its own minutes and zone; easy from its own minutes
    assert 55 <= iv["estimated_tss"] <= 90
    assert 15 <= ez["estimated_tss"] <= 45
    # C race replaces long run
    assert not any(s["structure"].get("run_subtype") == "longrun" for s in specs)


def test_b_race_mini_taper(monkeypatch):
    _fake_est(monkeypatch, 90)
    specs = draft_week(WS, phase="mini_taper", training_tss=120, races=[_race("B", date(2026, 12, 13))])
    runs = _runs(specs)
    assert runs and all(s["estimated_tss"] > 0 for s in runs)
    total = sum(s["estimated_tss"] for s in specs if not (s["structure"] or {}).get("race"))
    assert total <= 120 * 1.1 + 1


def test_pinned_strength_exceeds_budget_no_zero_runs():
    notes = []
    specs = draft_week(WS, phase="build", training_tss=40, notes_out=notes)
    runs = _runs(specs)
    assert all(s["estimated_tss"] > 0 for s in runs)
    # floor: never below 60% of own structure TSS
    for s in runs:
        own = _run_tss(s["structure"]["duration_minutes"], s["structure"]["run_subtype"])
        assert s["estimated_tss"] >= 0.6 * own - 0.1
    assert all(s["estimated_tss"] >= 0 for s in specs)
    assert notes in ([], [EASY_DROPPED_NOTE])


def test_easy_dropped_with_note():
    notes = []
    specs = draft_week(WS, phase="build", training_tss=60, notes_out=notes)
    assert notes == [EASY_DROPPED_NOTE]
    for s in specs:
        if s["session_type"] not in ("rest", "strength", "plyo"):
            assert s["estimated_tss"] > 0


def test_2080_target_card_renders_draft_notes():
    """Scope: the drop note shows on the target card (Training > Week)."""
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent / "frontend" / "js"
    board = (root / "v2-plan-week-board.js").read_text()
    assert "draft_notes" in board and "/api/week-draft/preview" in board
    # #2100: the target card is gone; the note shows under the header progress bar.
    assert "wl.draft_notes" in board and "v3-draft-notes" in board
