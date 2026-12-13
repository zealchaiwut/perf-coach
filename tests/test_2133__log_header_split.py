"""#2133 — Log header: done training only, race ahead separately; Still ahead = board cards."""
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from backend.services import week_view as wv

LOG_JS = (Path(__file__).resolve().parents[1] / "frontend/js/v2-training-log.js").read_text()
WS, WE, TODAY = date(2026, 12, 7), date(2026, 12, 13), date(2026, 12, 12)


def test_header_reads_done_and_race_ahead():
    assert "'done ' + Math.round(trainDone)" in LOG_JS
    assert "race ahead ' + Math.round(raceAhead)" in LOG_JS
    assert "trainDone + trainPlanned" not in LOG_JS


def _row(d, status="planned", plan_source="coach", matched=None, st="run", struct=None):
    return SimpleNamespace(planned_date=d, status=status, plan_source=plan_source, matched_workout_id=matched,
                           session_type=st, structure=struct or {})


def test_still_ahead_counts_only_board_visible_rows():
    f = wv._remaining_planned_row
    ok = _row(date(2026, 12, 12))
    assert f(ok, WS, WE, TODAY)
    for bad in (
        _row(date(2026, 12, 12), status="done_manual"),      # shown as done, no card
        _row(date(2026, 12, 12), status="done_auto"),
        _row(date(2026, 12, 12), plan_source="draft"),       # draft strip, not a planned card
        _row(date(2026, 12, 12), status="skipped"),
        _row(date(2026, 12, 11)),                            # past-dated: missed, not ahead
        _row(date(2026, 12, 12), matched="w1"),
        _row(date(2026, 12, 13), struct={"race": True}),     # race has its own number
    ):
        assert not f(bad, WS, WE, TODAY)
