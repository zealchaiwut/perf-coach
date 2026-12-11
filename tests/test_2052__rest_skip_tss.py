"""#2052 — rest days never missed; skip works for every type; no negative TSS."""
from datetime import date, timedelta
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


class _FakeSession:
    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def commit(self): pass
    def refresh(self, row): pass


def _row(uid, typ, name):
    from backend.models import PlannedSession
    return PlannedSession(id=uuid4(), user_id=uid, planned_date=FRI, session_type=typ,
                          name=name, status="planned", structure=None)


def test_skip_returns_200_for_every_type_and_unskip_round_trips(as_user, monkeypatch):
    import backend.main as m
    uid = uuid4()
    as_user(uid)
    rows = {str(r.id): r for r in (
        _row(uid, "strength", "Strength A · lower"),
        _row(uid, "plyo", "Plyo + heavy calf raise"),
        _row(uid, "run", "Easy run"),
    )}
    monkeypatch.setattr(m, "Session", _FakeSession)
    monkeypatch.setattr(m, "_get_planned_session_or_404", lambda s, pid, u: rows[pid])
    c = TestClient(app)
    for pid, r in rows.items():
        res = c.post(f"/api/planned-sessions/{pid}/skip", json={"reason": "sick"})
        assert res.status_code == 200, (r.name, res.text)
        assert res.json()["status"] == "skipped" and res.json()["skip_reason"] == "sick"
        res = c.post(f"/api/planned-sessions/{pid}/unskip")
        assert res.status_code == 200
        assert res.json()["status"] == "planned" and res.json()["skip_reason"] is None
        assert c.post(f"/api/planned-sessions/{pid}/skip").status_code == 200  # no reason
        assert rows[pid].skip_reason is None


def test_rest_row_cannot_be_skipped(as_user, monkeypatch):
    import backend.main as m
    uid = uuid4()
    as_user(uid)
    r = _row(uid, "rest", "Rest")
    monkeypatch.setattr(m, "Session", _FakeSession)
    monkeypatch.setattr(m, "_get_planned_session_or_404", lambda s, pid, u: r)
    assert TestClient(app).post(f"/api/planned-sessions/{r.id}/skip").status_code == 422


def test_skip_label_is_human_readable():
    from backend.services.training_month import skip_label
    assert skip_label(None) == "Skipped"
    assert skip_label("sick") == "Skipped · sick"
    assert skip_label("travel") == "Skipped · travel"
    assert skip_label("coach_changed") == "Skipped · coach changed"
    assert skip_label("other") == "Skipped · other"


def test_month_item_keeps_skipped_session_with_label():
    from backend.services.week_view import build_week_view
    row = _row(uuid4(), "run", "Easy run")
    row.status, row.skip_reason = "skipped", "coach_changed"

    def _planned_item(_s, r, today):
        v = build_week_view([r], [], r.planned_date - timedelta(days=r.planned_date.weekday()), today)
        return next(i for d in v["days"] for i in d["items"] if i["planned_id"] == str(r.id))
    item = _planned_item(None, row, TODAY)
    assert item["status"] == "skipped"
    assert item["skip_label"] == "Skipped · coach changed"
    assert item["tss"] is None
    row.skip_reason = None
    assert _planned_item(None, row, TODAY)["skip_label"] == "Skipped"


def test_negative_duration_does_not_make_negative_tss():
    bad = {"blocks": [{"duration_min": -30}, {"duration_min": 10, "repeat": 2, "rest_min": -5}]}
    assert _planned_duration_minutes("run", bad) == 20
    base = {"run_pace_min_per_km": {}, "run_tss_per_min": 1.2, "strength_tss_per_min": 0.5}
    for struct in (bad, {"duration_minutes": 45, "target_tss": -3}, {"blocks": [{"duration_min": -9}]}):
        est = estimate_planned_session_metrics(base, "run", struct)
        assert est["estimated_tss"] is None or est["estimated_tss"] >= 0
    neg = estimate_planned_session_metrics({**base, "run_tss_per_min": -1.0}, "run", {"duration_minutes": 45})
    assert neg["estimated_tss"] is not None and neg["estimated_tss"] > 0


def test_week_view_tss_never_negative():
    v = build_week_view([P("p", date(2026, 12, 9))], [], TODAY, TODAY, estimate_tss=lambda r: -3)
    assert v["totals"]["planned_tss"] == 0
