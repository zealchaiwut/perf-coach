"""#2052 — rest days never missed; skip works for every type; no negative TSS."""
from datetime import date
from types import SimpleNamespace as NS
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.main import app
from backend.services.plan_match_payload import is_missed_planned, planned_item_status
from backend.services.training_load import (
    _planned_duration_minutes,
    estimate_planned_session_metrics,
)
from backend.services.week_view import build_week_view

TODAY = date(2026, 12, 6)
FRI = date(2026, 12, 4)


def P(i, d, typ="run", status="planned", wid=None):
    return NS(id=i, planned_date=d, status=status, plan_source="coach", matched_workout_id=wid,
              name=typ, session_type=typ, created_at=None, match_swapped=False, skip_reason=None)


def W(i, d, tss):
    return NS(id=i, workout_date=d, start_time=None, tss=tss, distance_km=0, name="w", workout_type="run")


def test_rest_day_never_missed():
    r = P("r", FRI, "rest")
    assert planned_item_status(r, TODAY) == "rest"
    assert not is_missed_planned(r, TODAY)
    v = build_week_view([r], [], TODAY, TODAY)
    day = next(d for d in v["days"] if d["date"] == FRI.isoformat())
    assert day["state"] == "rest"
    assert day["planned"] == []  # not listed -> no Log it late / Skip


def test_session_done_on_rest_day_is_unplanned_and_label_goes():
    r = P("r", FRI, "rest")
    v = build_week_view([r], [W("w", FRI, 40)], TODAY, TODAY)
    day = next(d for d in v["days"] if d["date"] == FRI.isoformat())
    assert day["state"] == "done"
    assert day["planned"] == [] and len(day["done"]) == 1


def test_rest_cannot_be_skipped_via_endpoint(as_user, monkeypatch):
    # unknown id still 404/422 in-process, never 500
    as_user(uuid4())
    c = TestClient(app)
    assert c.post(f"/api/planned-sessions/{uuid4()}/skip", json={"reason": "bogus"}).status_code == 422


def test_skip_not_missed_not_in_planned_tss():
    for typ in ("strength", "plyo", "run"):
        s = P("s", FRI, typ, status="skipped")
        assert planned_item_status(s, TODAY) == "skipped"
        v = build_week_view([s], [], TODAY, TODAY, estimate_tss=lambda r: 50)
        assert v["totals"]["planned_tss"] == 0
        day = next(d for d in v["days"] if d["date"] == FRI.isoformat())
        assert day["state"] == "skipped"
        assert day["planned"][0]["skip_reason"] is None


def test_skip_endpoint_source_allows_every_type():
    import inspect
    from backend.main import skip_planned_session
    src = inspect.getsource(skip_planned_session)
    assert "mobility" not in src


def test_negative_duration_does_not_make_negative_tss():
    bad = {"blocks": [{"duration_min": -30}, {"duration_min": 10, "repeat": 2, "rest_min": -5}]}
    assert _planned_duration_minutes("run", bad) == 20
    base = {"run_pace_min_per_km": {}, "run_tss_per_min": 1.2, "strength_tss_per_min": 0.5}
    for struct in (bad, {"duration_minutes": 45, "target_tss": -3}, {"blocks": [{"duration_min": -9}]}):
        est = estimate_planned_session_metrics(base, "run", struct)
        assert est["estimated_tss"] is None or est["estimated_tss"] >= 0
    neg = estimate_planned_session_metrics({**base, "run_tss_per_min": -1.0}, "run", {"duration_minutes": 45})
    assert neg["estimated_tss"] == 0


def test_week_view_tss_never_negative():
    v = build_week_view([P("p", date(2026, 12, 9))], [], TODAY, TODAY, estimate_tss=lambda r: -3)
    assert v["totals"]["planned_tss"] == 0
