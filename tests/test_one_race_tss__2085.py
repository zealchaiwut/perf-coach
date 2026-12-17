"""#2085 — one race TSS everywhere; footer planned longest run; guard note."""
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.services.race_day_tss import race_week_payload
from backend.services.race_tss_estimate import estimate_race_tss

ROOT = Path(__file__).resolve().parent.parent
LOG_JS = (ROOT / "frontend/js/v2-training-log.js").read_text()
SEASON_JS = (ROOT / "frontend/js/v3-season.js").read_text()


def _race():
    return SimpleNamespace(
        id="r1", name="Adda Half Marathon", race_date=date(2026, 12, 13), status="planned",
        priority="B", race_type="race", role=None, distance_km=21.1,
        goal_time_seconds=6000, actual_time_seconds=None, user_id=None,
        tss_if_override=None, planned_rpe=8,
    )


def test_week_payload_matches_estimate_race_tss():
    """AC: Adda shows the same TSS on Season and in week rollups (Log / board / Home)."""
    r = _race()
    expect = estimate_race_tss(r, None, session=MagicMock()).get("tss")
    out = race_week_payload(
        MagicMock(), None, date(2026, 12, 7), date(2026, 12, 13),
        races=[r], workouts=[], allow_finish_estimate=False,
    )
    assert out[0]["tss"] == expect
    assert expect >= 0


def test_log_header_shows_training_plus_race_not_merged_plan():
    assert "race ahead ' + Math.round(raceAhead)" in LOG_JS  # #2133: done + race ahead


def test_footer_shows_planned_longest_with_date_and_so_far():
    assert '(sum.planned_longest_km ? " (planned)" : "")' in SEASON_JS
    assert 'soFar = kmTxt(sum.longest_run_km) + " km" + (sum.longest_run_date' in SEASON_JS


def test_planned_longest_includes_planned_long_run_races():
    from backend.services.season_overview import _planned_longest_run

    race = SimpleNamespace(role="long_run", distance_km=34.0, race_date=date(2027, 2, 7))
    s = MagicMock()
    q = s.query.return_value
    q.filter.return_value = q
    q.all.side_effect = [[], [race]]
    out = _planned_longest_run(s, "u", None, None)
    assert out == {"km": 34.0, "date": "2027-02-07"}


def test_estimate_tile_guard_note_only_when_applied():
    assert "data-estimate-guard" in SEASON_JS
    assert "g && g.applied" in SEASON_JS
