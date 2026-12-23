"""#2334 session priority ("Add to plan"): placement, waiting weeks, and its life (added, drafted, discarded,
kept, undone). In-memory SQLite for the DB parts; no HTTP."""
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy.orm import Session

from backend.models import PlannedSession, SessionPriority, User
from backend.services import athlete_profile as ap, session_builder as sb, session_priority as sp
from backend.services import week_draft as wd
from backend.services.run_derive import zone_view
from backend.services.week_draft import draft_week
from backend.services.week_slots import with_priority
from tests._sqlite_seed__2128 import make_engine

WS = date(2026, 12, 21)
R1 = {"slot": "race_pace", "step": "R1"}
GOAL = {"pace_s_per_km": 384}  # 6:24/km


def _q(specs):
    return sorted([s for s in specs if s["session_type"] == "run" and s["structure"].get("slot") in ("threshold", "intervals", "race_pace")],
                  key=lambda s: s["planned_date"])


def _ctx():
    th = {"cp": {"value": 297}, "threshold_pace": {"value": 360}}
    prof = {"thresholds": th, "zones": ap.build_zones(297, 360), "goal_pace": GOAL,
            "history": {"longest_run_4w": {"minutes": 120}}, "strength": {}, "inputs": {"checkin": None, "pain_flags": []}}
    return {"profile": prof, "ladder_state": {}, "ladder_source": {}, "history": [], "tsb": None,
            "today": date(2026, 12, 14), "strength_templates": sb.templates_from_tagged(None)}


def _week(phase="build", tss=400, **kw):
    return draft_week(WS, phase=phase, training_tss=tss, notes_out=kw.pop("notes", None), **kw)


# ── placement ───────────────────────────────────────────────────────────────
def test_with_priority_puts_it_first_and_moves_the_rest_down():
    pair = [("threshold", ("T1",)), ("intervals", ("I1",))]
    out = with_priority(pair, 2, "race_pace", "R1")
    assert out == [("race_pace", ("R1",)), ("threshold", ("T1",))]
    assert with_priority(pair, 1, "race_pace", "R1") == [("race_pace", ("R1",))]


def test_with_priority_replaces_same_slot_entry():
    pair = [("threshold", ("T1", "T2")), ("intervals", ("I1",))]
    assert with_priority(pair, 2, "threshold", "T3") == [("threshold", ("T3",)), ("intervals", ("I1",))]


def test_r1_priority_is_first_quality_and_threshold_second():
    specs = _week(priority=R1, tss=420, stage="late")
    q = _q(specs)
    # "first" = first place in the quality list (it gets the quality-role day); threshold moves to second
    r1 = next(s for s in q if s["structure"]["slot"] == "race_pace")
    assert r1["structure"]["ladder_step"] == "R1" and r1["structure"]["variant"] == "goal_pace_blocks"
    assert [s["structure"]["slot"] for s in q if s is not r1] == ["threshold"]
    assert r1["planned_date"].weekday() == 2  # the quality-role day, which the first quality takes


def test_in_mid_stage_the_phases_first_choice_becomes_second():
    q = _q(_week(priority=R1, tss=420, stage="mid"))
    assert sorted(s["structure"]["slot"] for s in q) == ["intervals", "race_pace"]


def test_priority_session_is_first_even_when_the_phase_would_not_pick_it():
    base = _q(_week(tss=420))
    assert all(s["structure"]["slot"] != "race_pace" for s in base)
    assert any(s["structure"]["slot"] == "race_pace" and s["structure"]["ladder_step"] == "R1" for s in _q(_week(priority=R1, tss=420)))


def test_priority_with_one_quality_place_takes_it():
    q = _q(_week(priority=R1, tss=200))
    assert len(q) == 1 and q[0]["structure"]["ladder_step"] == "R1"


@pytest.mark.parametrize("phase", ["recovery", "taper", "mini_taper", "race_week", "easier"])
def test_priority_waits_in_recovery_taper_weeks_and_says_why(phase):
    notes: list = []
    base = draft_week(WS, phase=phase, training_tss=250)
    specs = draft_week(WS, phase=phase, training_tss=250, priority=R1, notes_out=notes)
    assert [s["name"] for s in specs] == [s["name"] for s in base]
    assert any("R1 Race pace is waiting" in n and phase.replace("_", " ") in n for n in notes)


def test_priority_waits_in_a_week_with_recovery_days():
    days = [{"phase": "recovery"}] * 2 + [{"phase": "build"}] * 5
    notes: list = []
    specs = draft_week(WS, phase="build", training_tss=300, days=days, priority=R1, notes_out=notes)
    assert all(s["structure"].get("slot") != "race_pace" for s in specs)
    assert any("is waiting" in n and "recovery" in n for n in notes)


def test_priority_waits_in_a_fully_blocked_week():
    days = [{"phase": "blocked", "label": "Travel"}] * 7
    notes: list = []
    specs = draft_week(WS, phase="build", training_tss=300, days=days, priority=R1, notes_out=notes)
    assert all(s["structure"].get("slot") != "race_pace" for s in specs)
    assert any("is waiting" in n and "whole week is blocked" in n for n in notes)


def test_no_priority_is_unchanged():
    assert _week(priority=None) == _week()


def test_priority_works_with_guided_options_quality_order():
    q = _q(_week(priority=R1, tss=450, options={"quality": ["intervals", "threshold"]}))
    r1 = next(s for s in q if s["structure"]["slot"] == "race_pace")
    assert r1["planned_date"].weekday() == 2 and [s["structure"]["slot"] for s in q if s is not r1] == ["intervals"]


def test_priority_respects_a_kept_quality_session():
    from backend.services.week_draft import fixed_item

    kept = [fixed_item(date(2026, 12, 23), "run", "Tempo T1", "tempo", 60, source="kept")]
    specs = draft_week(WS, phase="build", training_tss=420, fixed=kept, priority=R1)
    q = _q(specs)
    assert len(q) + 1 <= 2 and all(s["planned_date"] != date(2026, 12, 23) for s in specs)


def test_r1_priority_carries_goal_race_pace_and_power():
    """AC 3: a test user in build with R1 as priority gets R1 first, with goal race pace and power."""
    specs = _week(priority=R1, tss=420, layer2=_ctx(), threshold_pace=360, stage="mid", weeks_to_a=10)
    first = next(s for s in _q(specs) if s["structure"]["slot"] == "race_pace")
    assert first["structure"]["ladder_step"] == "R1" and first["name"].startswith("Race pace")
    work = next(s for s in (first["structure"].get("sections") or []) if (s.get("target") or {}).get("zone") == "race_pace"
                or s.get("zone") == "race_pace")
    assert work
    zv = zone_view("race_pace", {"thresholds": _ctx()["profile"]["thresholds"], "zones": _ctx()["profile"]["zones"], "goal_pace": GOAL})
    assert zv["pace_text"] == "6:19–6:29/km" and zv["power"]["mid_w"] and zv["power_text"].endswith("W")


# ── life of a priority ──────────────────────────────────────────────────────
@pytest.fixture()
def env():
    eng = make_engine()
    uid = uuid.uuid4()
    with Session(eng) as db:
        db.add(User(id=uid, name="t2334", is_active=True))
        db.commit()
    with Session(eng) as db:
        yield db, uid


def test_added_replaces_and_validates(env):
    db, uid = env
    assert sp.set_priority(db, uid, "race_pace", "R1") == {"slot": "race_pace", "step": "R1", "target_week": None}
    assert sp.set_priority(db, uid, "threshold", "T2", WS)["step"] == "T2"  # one priority per user
    assert db.query(SessionPriority).count() == 1
    with pytest.raises(ValueError):
        sp.set_priority(db, uid, "tempo", "R1")
    with pytest.raises(ValueError):
        sp.set_priority(db, uid, "race_pace", "T1")


def test_active_priority_target_week(env):
    db, uid = env
    sp.set_priority(db, uid, "race_pace", "R1", WS)
    assert sp.active_priority(db, uid, WS)["step"] == "R1"
    assert sp.active_priority(db, uid, WS + timedelta(days=3))["step"] == "R1"  # any day of that week
    assert sp.active_priority(db, uid, WS + timedelta(days=7)) is None
    sp.set_priority(db, uid, "race_pace", "R1", None)
    assert sp.active_priority(db, uid, WS + timedelta(days=14))["step"] == "R1"


def _planned(db, uid, day, source, status, slot="race_pace", step="R1"):
    r = PlannedSession(id=uuid.uuid4(), user_id=uid, planned_date=day, session_type="run", name="Race pace",
                       plan_source=source, status=status, session_v2={"slot": slot, "ladder_step": step})
    db.add(r)
    db.flush()
    return r


def test_drafted_keeps_the_priority(env):
    db, uid = env
    sp.set_priority(db, uid, "race_pace", "R1")
    _planned(db, uid, date(2026, 12, 24), "draft", "draft")
    assert sp.end_if_kept(db, uid) is False and sp.active_priority(db, uid, WS)["step"] == "R1"


def test_discarded_brings_it_back(env):
    db, uid = env
    sp.set_priority(db, uid, "race_pace", "R1")
    _planned(db, uid, date(2026, 12, 24), "draft", "draft")
    wd.discard_week_drafts(db, uid, WS)
    assert db.query(PlannedSession).count() == 0
    assert sp.active_priority(db, uid, WS)["step"] == "R1"  # the next draft brings it back


def test_kept_ends_it(env):
    db, uid = env
    sp.set_priority(db, uid, "race_pace", "R1")
    _planned(db, uid, date(2026, 12, 24), "mine", "planned")
    assert sp.active_priority(db, uid, WS) is None
    assert sp.end_if_kept(db, uid) is True and sp.get_priority(db, uid) is None


def test_coach_session_ends_it(env):
    db, uid = env
    sp.set_priority(db, uid, "race_pace", "R1")
    _planned(db, uid, date(2026, 12, 24), "coach", "planned")
    assert sp.end_if_kept(db, uid) is True


def test_other_step_kept_does_not_end_it(env):
    db, uid = env
    sp.set_priority(db, uid, "race_pace", "R1")
    _planned(db, uid, date(2026, 12, 24), "mine", "planned", "threshold", "T1")
    assert sp.end_if_kept(db, uid) is False


def test_undone_ends_it(env):
    db, uid = env
    sp.set_priority(db, uid, "race_pace", "R1")
    assert sp.clear_priority(db, uid) is True and sp.clear_priority(db, uid) is False
    assert sp.active_priority(db, uid, WS) is None


def test_priority_is_per_user(env):
    db, uid = env
    other = uuid.uuid4()
    db.add(User(id=other, name="o", is_active=True))
    db.flush()
    sp.set_priority(db, uid, "race_pace", "R1")
    assert sp.active_priority(db, other, WS) is None


# ── this week: propose as a draft ───────────────────────────────────────────
def test_this_week_refuses_when_phase_allows_no_quality(env, monkeypatch):
    db, uid = env
    monkeypatch.setattr(wd, "preview_week", lambda *a, **k: {
        "sessions": [], "phase": "taper", "training_tss": 200, "draft_notes": ["R1 Race pace is waiting · taper week"]})
    with pytest.raises(sp.PriorityRefused) as e:
        sp.propose_for_week(db, uid, WS, "race_pace", "R1")
    assert e.value.offer == "next_draft" and "taper" in e.value.reason
    assert sp.get_priority(db, uid) is None


def test_this_week_replaces_a_drafted_quality_never_a_kept_one(env, monkeypatch):
    db, uid = env
    drafted = _planned(db, uid, date(2026, 12, 24), "draft", "draft", "threshold", "T2")
    spec = {"planned_date": "2026-12-24", "session_type": "run", "name": "Race pace 2 × 15 min", "notes": None,
            "estimated_tss": 60, "plan_source": "draft",
            "structure": {"slot": "race_pace", "ladder_step": "R1", "duration_minutes": 60, "run_subtype": "tempo", "target_tss": 60}}
    monkeypatch.setattr(wd, "preview_week", lambda *a, **k: {"sessions": [spec], "phase": "build", "training_tss": 300, "draft_notes": []})
    out = sp.propose_for_week(db, uid, WS, "race_pace", "R1")
    assert out["proposed"] and out["date"] == "2026-12-24"
    rows = db.query(PlannedSession).filter(PlannedSession.user_id == uid).all()
    assert len(rows) == 1 and rows[0].plan_source == "draft" and rows[0].session_v2["slot"] == "race_pace"
    assert sp.get_priority(db, uid).target_week == WS


def test_this_week_kept_day_returns_reason_and_offers_next_draft(env, monkeypatch):
    db, uid = env
    _planned(db, uid, date(2026, 12, 24), "mine", "planned", "threshold", "T2")
    spec = {"planned_date": "2026-12-24", "session_type": "run", "name": "Race pace", "notes": None, "estimated_tss": 60,
            "plan_source": "draft", "structure": {"slot": "race_pace", "ladder_step": "R1", "duration_minutes": 60}}
    monkeypatch.setattr(wd, "preview_week", lambda *a, **k: {"sessions": [spec], "phase": "build", "training_tss": 300, "draft_notes": []})
    with pytest.raises(sp.PriorityRefused) as e:
        sp.propose_for_week(db, uid, WS, "race_pace", "R1")
    assert e.value.offer == "next_draft"
    kept = db.query(PlannedSession).filter(PlannedSession.user_id == uid).all()
    assert len(kept) == 1 and kept[0].plan_source == "mine"  # the kept session is untouched
