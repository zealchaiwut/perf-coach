"""#2281 T-5: Sunday check-in Next week block. In-process, no live HTTP, no real DB."""
import uuid
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.services import checkin_next_week as cnw
from backend.services import week_draft as wd
from backend.services import weekly_checkin as wc

WS_NEXT = date(2026, 12, 21)  # Monday of the coming week
UID = uuid.uuid4()


def _row(**kw):
    base = dict(week_start=date(2026, 12, 14), next_blocked=[], next_hours=None, soreness=[], focus=None,
                feet=None, bed_bucket=None, motivation=None, completed_at=None, drafted_at=None, updated_at=None,
                user_id=UID)
    base.update(kw)
    return SimpleNamespace(**base)


# AC: check-in opens Sunday for the coming week
def test_opens_sunday_and_late_checkin_stays_open():
    ws = date(2026, 12, 14)
    assert wc.target_checkin_week_start(date(2026, 12, 20)) == ws  # Sunday
    assert wc.checkin_open_for_week(date(2026, 12, 19), ws) is False
    assert wc.checkin_open_for_week(date(2026, 12, 20), ws) is True
    assert wc.target_checkin_week_start(date(2026, 12, 22)) == ws  # late
    assert cnw.next_week_start(ws) == WS_NEXT


# Next week block validation
def test_normalizers():
    assert cnw.normalize_blocked([{"day": 2, "mode": "easy"}, {"day": 0}]) == [{"day": 0, "mode": "none"}, {"day": 2, "mode": "easy"}]
    assert cnw.normalize_soreness([{"area": "calf", "severity": "light"}, {"area": "none"}]) == [{"area": "calf", "severity": "light"}]
    assert cnw.normalize_hours("7") == 7.0
    for bad in (lambda: cnw.normalize_blocked([{"day": 7}]), lambda: cnw.normalize_blocked([{"day": 1, "mode": "x"}]),
                lambda: cnw.normalize_soreness([{"area": "toe"}]), lambda: cnw.normalize_soreness([{"area": "calf", "severity": "bad"}]),
                lambda: cnw.normalize_hours(0), lambda: cnw.normalize_focus("fast")):
        with pytest.raises(ValueError):
            bad()


def test_save_next_week_stores_fields():
    r = _row()
    cnw.save_next_week(r, next_blocked=[{"day": 3, "mode": "easy"}], next_hours=7, soreness=[{"area": "calf", "severity": "light"}], focus="push")
    assert r.next_blocked == [{"day": 3, "mode": "easy"}] and r.next_hours == 7.0 and r.focus == "push"
    assert r.soreness == [{"area": "calf", "severity": "light"}]


# blocked days are THIS week only, through the blocked-ranges owner
def test_blocked_days_become_single_day_ranges_for_that_week_only():
    from backend.services.v3_load_plan import _blocked_ranges, validate_blocked_ranges

    ci = {"hours": 7.0, "blocked": [{"day": 1, "mode": "none"}, {"day": 4, "mode": "easy"}]}
    over = cnw.draft_settings(ci, {"blocked_ranges": [{"start": "2027-02-01", "end": "2027-02-03", "label": "Travel"}]}, WS_NEXT)
    assert over["hours_available"] == 7.0
    assert validate_blocked_ranges(over["blocked_ranges"][:2]) is None
    got = _blocked_ranges(over)
    assert (date(2026, 12, 22), date(2026, 12, 22), cnw.BLOCK_LABEL, "none") in got
    assert (date(2026, 12, 25), date(2026, 12, 25), cnw.BLOCK_LABEL, "easy") in got
    assert any(g[0] == date(2027, 2, 1) for g in got)  # existing ranges kept
    assert cnw.draft_settings(None, {}, WS_NEXT) == {}


# focus: -15% / +5% never above the ramp limit
def test_focus_adjust():
    assert cnw.focus_adjust(300, 300, "normal", 40, 4)[:2] == (300, 300)
    t, tg, note = cnw.focus_adjust(300, 300, "easier", 40, 4)
    assert t == pytest.approx(255) and tg == pytest.approx(255) and "-15%" in note
    t, _, note = cnw.focus_adjust(300, 300, "push", 40, 4)
    assert t == pytest.approx(315) and "+5%" in note
    # ramp limit binds: ctl 40 -> max +0.01 gives a cap far below 315
    t, _, note = cnw.focus_adjust(300, 300, "push", 40, 0.01)
    assert t == 300 and "ramp limit" in note


# soreness: light = notice only; real feeds the rules (no plyo, first quality easy)
def test_soreness_light_vs_real():
    light = {"soreness": [{"area": "calf", "severity": "light"}]}
    real = {"soreness": [{"area": "calf", "severity": "real"}]}
    assert cnw.pain_flags_from(light) == [] and "Calf" in cnw.light_notes(light)[0]
    assert cnw.pain_flags_from(real)[0]["area"] == "calf"
    l2 = {"profile": {"inputs": {"checkin": None, "pain_flags": []}}}
    out = cnw.layer2_with_checkin(l2, {**real, "feet": 2})
    assert out["profile"]["inputs"]["pain_flags"][0]["severity"] == "real"
    assert out["profile"]["inputs"]["checkin"]["feet"] == 2
    assert l2["profile"]["inputs"]["pain_flags"] == []  # cached profile never mutated
    from backend.services import session_builder as sb
    fb = sb.feedback_rules([], checkin=out["profile"]["inputs"]["checkin"], pain_flags=out["profile"]["inputs"]["pain_flags"])
    assert fb["no_plyo"] and fb["first_quality_easy"]


# AC 1 (mapping part): hours 7 + calf light drafts with the documented effects
def test_hours_7_calf_light_effects_on_draft():
    ci = {"hours": 7.0, "blocked": [], "soreness": [{"area": "calf", "severity": "light"}], "focus": "normal"}
    over = cnw.draft_settings(ci, {}, WS_NEXT)
    specs = wd.draft_week(WS_NEXT, phase="build", target_tss=329, training_tss=329, settings=over, notes_out=(notes := []))
    run_min = sum(float(s.get("minutes") or 0) for s in specs if s["session_type"] == "run")
    assert run_min <= 7 * 60 + 1  # capped by the check-in hours
    assert cnw.layer2_with_checkin({"profile": {"inputs": {"pain_flags": []}}}, ci)["profile"]["inputs"]["pain_flags"] == []  # light: no rule change


# AC 2: a late check-in after keeping one session does not re-draft
def test_late_checkin_with_kept_session_does_not_redraft(monkeypatch):
    calls = []
    monkeypatch.setattr(wd, "apply_draft", lambda *a, **k: calls.append(("apply", k)))
    monkeypatch.setattr(wd, "discard_week_drafts", lambda *a, **k: calls.append(("discard",)))
    kept = SimpleNamespace(plan_source="mine", matched_workout_id=None, status="planned")
    db = MagicMock()
    db.query.return_value.filter.return_value.all.return_value = [kept]
    row = _row()
    res = cnw.complete_and_draft(db, UID, row)
    assert res["drafted"] is False and res["reason"] == "kept_or_done" and calls == []
    assert row.drafted_at is None


def test_checkin_with_only_drafts_redrafts(monkeypatch):
    calls = []
    monkeypatch.setattr(wd, "apply_draft", lambda *a, **k: calls.append(("apply", k.get("checkin"))))
    monkeypatch.setattr(wd, "discard_week_drafts", lambda *a, **k: calls.append(("discard",)))
    drafty = SimpleNamespace(plan_source="draft", matched_workout_id=None, status="draft")
    db = MagicMock()
    db.query.return_value.filter.return_value.all.return_value = [drafty]
    row = _row(next_hours=7, soreness=[{"area": "calf", "severity": "light"}], completed_at=datetime.now(timezone.utc))
    res = cnw.complete_and_draft(db, UID, row)
    assert res["drafted"] is True and [c[0] for c in calls] == ["discard", "apply"]
    assert calls[1][1]["hours"] == 7.0 and row.drafted_at is not None


# board line text
def test_checkin_line_variants():
    db = MagicMock()
    q = db.query.return_value.filter.return_value
    q.first.return_value = None
    assert cnw.checkin_line(db, UID, WS_NEXT) is None
    q.first.return_value = _row(drafted_at=datetime.now(timezone.utc))
    assert cnw.checkin_line(db, UID, WS_NEXT) == {"kind": "defaults", "text": "Check-in not done · draft used defaults"}
    q.first.return_value = _row(drafted_at=datetime.now(timezone.utc), completed_at=datetime.now(timezone.utc),
                                next_hours=7, soreness=[{"area": "calf", "severity": "light"}], focus="easier")
    ln = cnw.checkin_line(db, UID, WS_NEXT)
    assert ln["kind"] == "built" and ln["text"].startswith("Built from your check-in: ") and "hours 7 h" in ln["text"] and "calf light" in ln["text"]


def test_monday_job_marks_defaults(monkeypatch):
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None
    cnw.mark_defaults_drafted(db, UID, WS_NEXT)
    added = db.add.call_args[0][0]
    assert added.week_start == date(2026, 12, 14) and added.drafted_at is not None and added.completed_at is None


# endpoints
@pytest.fixture
def client(monkeypatch):
    from backend.auth import resolve_user
    from backend.main import app

    app.dependency_overrides[resolve_user] = lambda: SimpleNamespace(id=UID, is_admin=False)
    yield TestClient(app)
    app.dependency_overrides.pop(resolve_user, None)


def test_preview_and_patch_endpoints(client, monkeypatch):
    from backend.routers import performance_axes as pa
    import backend.services.weekly_checkin as wcm

    row = _row()
    monkeypatch.setattr(wcm, "get_or_create_checkin", lambda db, uid, today: (row, {"week_start": "2026-12-14"}))
    monkeypatch.setattr(wcm, "checkin_payload", lambda db, r, m, t: {"next_week": {"hours": r.next_hours}})
    seen = {}
    monkeypatch.setattr(cnw, "build_preview", lambda db, uid, r, ci: seen.setdefault("ci", ci) and {"effects": [], "signals": []})
    monkeypatch.setattr(cnw, "complete_and_draft", lambda db, uid, r: {"drafted": True, "reason": None, "week_start": "2026-12-21"})
    monkeypatch.setattr(pa, "Session", lambda e: MagicMock(__enter__=lambda s: MagicMock(), __exit__=lambda *a: False))
    r = client.post("/api/weekly-check-in/preview", json={"next_hours": 7, "soreness": [{"area": "calf", "severity": "light"}]})
    assert r.status_code == 200 and seen["ci"]["hours"] == 7.0 and seen["ci"]["soreness"][0]["area"] == "calf"
    assert client.post("/api/weekly-check-in/preview", json={"focus": "bogus"}).status_code == 422
    r = client.patch("/api/weekly-check-in", json={"next_hours": 7, "complete": True})
    assert r.status_code == 200 and r.json()["drafted"]["drafted"] is True and row.next_hours == 7.0
    assert client.patch("/api/weekly-check-in", json={"soreness": [{"area": "toe"}]}).status_code == 422
