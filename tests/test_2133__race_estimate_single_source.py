"""#2133 — one race estimate for header, card, next-week strip, Season list and week draft."""
from datetime import date
from types import SimpleNamespace

from backend.services import race_day_tss as rdt
from backend.services import v3_load_plan as v3
from backend.services import week_draft as wd


def _race():
    return SimpleNamespace(id="r", name="Bangsaen21", race_date=date(2026, 12, 20), priority="B", status="planned",
                           distance_km=21.1, goal_time_seconds=None, planned_rpe=9, user_id="u",
                           status_estimate_sec=None)


def test_all_callers_use_race_estimate(monkeypatch):
    monkeypatch.setattr(rdt, "race_estimate", lambda s, r: {"tss": 159, "duration_minutes": 100})
    r, sess = _race(), object()
    assert v3._race_tss_map([r], session=sess)[r.race_date][0]["tss"] == 159.0
    assert wd._race_specs_for_week(date(2026, 12, 14), [r], session=sess)[r.race_date]["tss"] == 159.0
