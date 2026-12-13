"""#2113 H-2: race kept out of planned, one race estimate, draft TSS never 0, race minutes from finish time."""
import uuid
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.services import week_draft as wd
from backend.services import week_view as wv
from backend.services.training_load import estimate_planned_session_metrics, intensity_tss

WS = date(2026, 12, 14)
BASELINE = {"run_pace_min_per_km": {}, "run_tss_per_min": None, "strength_tss_per_min": None}


def _row(d, st="run", structure=None, **kw):
    base = dict(id=uuid.uuid4(), planned_date=d, session_type=st, name="x", structure=structure or {},
                matched_workout_id=None, status="planned", plan_source="coach", user_id=uuid.uuid4())
    base.update(kw)
    return SimpleNamespace(**base)


def _race(d=date(2026, 12, 20), pri="B", rpe=6, km=21.1, goal=6000):
    return SimpleNamespace(race_date=d, priority=pri, name="Bangsaen21", status_estimate_sec=None,
                           planned_rpe=rpe, distance_km=km, goal_time_seconds=goal, status="planned",
                           user_id=uuid.uuid4(), id=uuid.uuid4())


# --- Planned and over-target exclude races -------------------------------------------------
def test_race_row_not_counted_as_planned_training():
    wk = date(2026, 12, 14)
    race = _row(date(2026, 12, 20), "run", {"race": {"priority": "B"}, "target_tss": 155})
    easy = _row(date(2026, 12, 15), "run", {"run_subtype": "easy", "duration_minutes": 45})
    total = wv._estimate_planned_tss_remaining(None, uuid.uuid4(), wk, date(2026, 12, 20), date(2026, 12, 11),
                                               planned_rows=[race, easy], baseline=BASELINE)
    assert 35 <= total <= 40  # race's 155 is not in it


def test_assembled_planned_tss_excludes_race():
    out = wv._assemble_week(ws=WS, we=date(2026, 12, 20), today=date(2026, 12, 11), workouts=[], planned_rows=[],
                            planned_tss_training=110, race_items=[{"tss": 155}], target_tss_val=110,
                            phase_label="build")
    assert out["planned_tss"] == 110 and out["race_planned_tss"] == 155


# --- One race estimate ----------------------------------------------------------------------
def test_race_card_uses_unified_estimate(monkeypatch):
    monkeypatch.setattr("backend.services.race_day_tss.race_estimate",
                        lambda s, r: {"tss": 159, "duration_minutes": 100.0})
    card = wv.race_cards_for(None, None, [_race()], WS, date(2026, 12, 20))["2026-12-20"]
    assert card["tss"] == card["estimated_tss"] == 159
    assert card["duration_min"] == 100


def test_unified_estimate_matches_payload_and_has_minutes():
    from backend.services.race_day_tss import race_estimate, _unified_race_tss
    r = _race()
    a, b = race_estimate(None, r), _unified_race_tss(None, r, allow_finish_estimate=True)
    assert a["tss"] == b["tss"] and a["duration_minutes"] == pytest.approx(100.0, abs=0.2)


# --- Race duration from finish time ---------------------------------------------------------
def test_race_spec_minutes_from_finish_not_tss():
    specs = wd.draft_week(WS, phase="race_week", training_tss=110, races=[_race()])
    rs = next(s for s in specs if s["structure"].get("race"))
    assert rs["structure"]["duration_minutes"] == 100
    assert rs["structure"]["duration_minutes"] != int(round(rs["estimated_tss"]))


# --- Draft TSS ------------------------------------------------------------------------------
def test_easy_45_min_about_35_to_40_everywhere():
    assert 35 <= intensity_tss("run", {"run_subtype": "easy"}, 45) <= 40
    est = estimate_planned_session_metrics(BASELINE, "run", {"run_subtype": "easy", "duration_minutes": 45})
    assert 35 <= est["estimated_tss"] <= 40


def test_zero_pin_never_gives_zero_run():
    est = estimate_planned_session_metrics(BASELINE, "run", {"duration_minutes": 45, "target_tss": 0})
    assert est["estimated_tss"] and est["estimated_tss"] > 0


def test_strength_never_zero():
    est = estimate_planned_session_metrics(BASELINE, "strength", {"duration_minutes": 30})
    assert est["estimated_tss"] > 0


def test_drafts_get_own_tss_not_budget_split():
    for budget in (40, 110, 300):
        specs = wd.draft_week(WS, phase="build", training_tss=budget, races=[])
        for s in specs:
            if s["session_type"] in ("run", "strength", "plyo"):
                assert s["estimated_tss"] > 0


# --- API refuses TSS <= 0 ------------------------------------------------------------------
@pytest.mark.parametrize("ptype,key", [("run", "target_tss"), ("strength", "target_tss"), ("run", "estimated_tss")])
@pytest.mark.parametrize("val", [0, -2])
def test_api_refuses_non_positive_tss(ptype, key, val):
    from fastapi import HTTPException
    from backend.main import _validate_planned_tss
    with pytest.raises(HTTPException) as e:
        _validate_planned_tss(ptype, {key: val})
    assert e.value.status_code == 422 and e.value.detail["field"] == key


def test_api_accepts_positive_and_other_types():
    from backend.main import _validate_planned_tss
    _validate_planned_tss("run", {"target_tss": 38})
    _validate_planned_tss("mobility", {"target_tss": 0})
    _validate_planned_tss("rest", {"target_tss": 0})


def test_post_endpoint_422_anonymous_or_validated():
    from backend.main import app, resolve_user
    app.dependency_overrides[resolve_user] = lambda: SimpleNamespace(id=uuid.uuid4(), is_admin=False)
    try:
        r = TestClient(app).post("/api/planned-sessions", json={
            "planned_date": "2026-12-20", "session_type": "run", "structure": {"target_tss": 0}})
        assert r.status_code == 422
    finally:
        app.dependency_overrides.pop(resolve_user, None)


# --- Log list header splits training and race -----------------------------------------------
def test_log_header_training_includes_done():
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / "frontend/js/v2-training-log.js").read_text()
    assert "roll.tss_race" in js and "trainDone" in js and "trainDone + trainPlanned" not in js  # #2133
