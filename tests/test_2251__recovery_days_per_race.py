"""#2251 recovery_days_for: race value > settings > priority defaults; windows follow it."""
from datetime import date, timedelta
from types import SimpleNamespace as NS

from backend.services.season import cut_seasons, recovery_days_for
from backend.services.v3_load_plan import _day_kinds, merge_v3_settings


def R(priority, rd=None, d=date(2026, 12, 20)):
    return NS(priority=priority, recovery_days=rd, race_date=d, name="R", season_start=None)


def test_defaults_by_priority():
    assert recovery_days_for(R("A"), {}) == 14
    assert recovery_days_for(R("B"), {}) == 4
    assert recovery_days_for(R("C"), {}) == 0


def test_settings_over_defaults():
    s = {"recovery_after_a_days": 10, "recovery_after_b_days": 2}
    assert recovery_days_for(R("A"), s) == 10
    assert recovery_days_for(R("B"), s) == 2


def test_race_value_over_settings_including_zero():
    s = {"recovery_after_b_days": 4}
    assert recovery_days_for(R("B", 1), s) == 1
    assert recovery_days_for(R("B", 0), s) == 0


def test_cut_seasons_uses_race_value():
    a1, a2 = R("A", 3, date(2026, 6, 1)), R("A", None, date(2027, 6, 1))
    s = cut_seasons([a1, a2], first_activity=date(2026, 1, 1))
    assert s[0]["recovery_end"] == date(2026, 6, 4)
    assert s[1]["start"] == date(2026, 6, 5)


def _kinds(rd):
    cfg = merge_v3_settings({})
    b = R("B", rd)
    ws = date(2026, 12, 21)
    return [k["kind"] for k in _day_kinds(ws, cfg, [b], [], date(2026, 6, 1), [])]


def test_bangsaen_one_day_recovery_only_monday():
    k = _kinds(1)
    assert k[0] == "recovery" and all(x != "recovery" for x in k[1:])


def test_zero_gives_no_recovery():
    assert "recovery" not in _kinds(0)


def test_endpoint_validates_and_saves_recovery_days(monkeypatch):
    import uuid as _u
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, event
    from sqlalchemy.pool import StaticPool
    import backend.main as m
    from backend.auth import resolve_user
    from backend.models import Race
    from backend.services import race_guard
    import backend.services.race_calibration as rc

    uid = _u.UUID("aaaaaaaa-0000-0000-0000-00000000a251")
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(eng, "connect")
    def _fn(dbapi, _rec):
        dbapi.create_function("now", 0, lambda: "2026-12-17 12:00:00")

    Race.__table__.create(eng)
    monkeypatch.setattr(m, "engine", eng)
    monkeypatch.setattr(rc, "after_race_write", lambda *a, **k: None)
    monkeypatch.setattr(m, "_race_dict_enriched", lambda s, u, r, autolink=False, settings=None: {"id": str(r.id), "recovery_days": r.recovery_days})
    monkeypatch.setattr(m, "_redraft_for_recovery", lambda *a, **k: {"old": a[3], "new": a[4], "redrafted_days": []})
    monkeypatch.setattr(m, "_recovery_effective", lambda s, u, r: r.recovery_days if r.recovery_days is not None else 4)
    m.app.dependency_overrides[resolve_user] = lambda: NS(id=uid, name="u", is_admin=False, is_active=True)
    try:
        from sqlalchemy.orm import Session
        with Session(eng) as s:
            r = Race(id=_u.uuid4(), user_id=uid, name="Bangsaen21", race_date=date(2026, 12, 20), priority="B", status="planned", race_type="race")
            s.add(r)
            s.commit()
            rid = str(r.id)
        c = TestClient(m.app)
        assert c.patch(f"/api/races/{rid}", json={"recovery_days": 29}).status_code == 422
        ok = c.patch(f"/api/races/{rid}", json={"recovery_days": 1})
        assert ok.status_code == 200 and ok.json()["recovery_days"] == 1
        assert ok.json()["recovery_redraft"]["old"] == 4 and ok.json()["recovery_redraft"]["new"] == 1
        back = c.patch(f"/api/races/{rid}", json={"recovery_days": None})
        assert back.json()["recovery_days"] is None
    finally:
        m.app.dependency_overrides.pop(resolve_user, None)
