"""#2311 X-3: session order rules. Easy after a race / recovery, at most one tempo in a recovery week,
hardest never first mid-week, 48 h always kept. Two users with different day roles."""
from datetime import date, timedelta

from backend.services.week_draft import draft_week, hard_days_check

WS = date(2026, 12, 21)
PACE = 360
TUE = date(2026, 12, 22)
ROLES_B = ["rest", "run", "strength", "quality", "run", "long", "run"]  # another user's week


def _days(rec=1, blocked=(6,)):
    return [{"date": (WS + timedelta(days=i)).isoformat(),
             "phase": "blocked" if i in blocked else ("recovery" if i < rec else "build"), "label": "Travel"}
            for i in range(7)]


def _draft(stage="mid", today=None, rec=1, blocked=(6,), roles=None, phase="build", tss=300, **kw):
    notes: list[str] = []
    st = {"day_roles": roles} if roles else None
    sp = draft_week(WS, phase=phase, stage=stage, training_tss=tss, planned_km=40, threshold_pace=PACE,
                    days=_days(rec, blocked), settings=st, today=today, notes_out=notes, **kw)
    return sp, notes


def _q(sp):
    return [s for s in sp if s["session_type"] == "run" and (s["structure"] or {}).get("run_subtype") in ("interval", "tempo", "threshold")]


def _long(sp):
    return [s for s in sp if (s["structure"] or {}).get("run_subtype") == "longrun"]


# AC1: regression week
def test_regression_week_from_tuesday():
    sp, notes = _draft(today=TUE)
    on_tue = [s for s in sp if s["planned_date"] == TUE]
    assert on_tue and all(s["session_type"] == "strength" or (s["structure"] or {}).get("run_subtype") == "easy" for s in on_tue)
    assert len(_q(sp)) <= 1
    assert all("Intervals" not in s["name"] and "Race pace" not in s["name"] for s in sp)
    assert _long(sp)[0]["planned_date"] == date(2026, 12, 26)
    assert not [s for s in sp if s["planned_date"] == date(2026, 12, 27)]  # Sun stays Travel
    assert hard_days_check(sp, 48)["ok"]
    assert any(n.startswith("Long run moved to Sat") for n in notes)


def test_regression_week_without_today_still_valid():
    sp, _ = _draft()
    assert len(_q(sp)) <= 1 and hard_days_check(sp, 48)["ok"]
    assert _long(sp)[0]["planned_date"] == date(2026, 12, 26)


# rule: first open day after the last recovery day is Easy
def test_first_open_day_after_recovery_has_no_quality():
    for roles in (None, ROLES_B):
        sp, _ = _draft(rec=2, roles=roles)
        first_open = WS + timedelta(days=2)
        assert not [s for s in _q(sp) if s["planned_date"] == first_open]


# rule: recovery week keeps at most one quality, tempo only
def test_recovery_week_one_tempo_only():
    for roles in (None, ROLES_B):
        for stage in ("early", "mid", "late"):
            sp, _ = _draft(stage=stage, roles=roles)
            q = _q(sp)
            assert len(q) <= 1
            assert all(s["structure"]["run_subtype"] == "tempo" and "tempo" in s["name"] for s in q)


def test_week_without_recovery_keeps_pair():
    sp, _ = _draft(rec=0, blocked=(), stage="mid", tss=400)
    assert len(_q(sp)) == 2


# rule: mid-week draft never puts the hardest session on today
def test_today_never_gets_quality():
    for roles in (None, ROLES_B):
        for today in (date(2026, 12, 22), date(2026, 12, 23)):
            sp, _ = _draft(rec=0, blocked=(), today=today, roles=roles, tss=400)
            assert not [s for s in _q(sp) if s["planned_date"] <= today]
            assert hard_days_check(sp, 48)["ok"]


# rule: 48 h kept, quality dropped (not the long run) when nothing fits
def test_long_run_kept_and_spacing_ok_with_late_start():
    sp, notes = _draft(rec=0, blocked=(), today=date(2026, 12, 25), tss=400)
    assert _long(sp)
    assert hard_days_check(sp, 48)["ok"]
    assert not _q(sp) or all(s["planned_date"] > date(2026, 12, 25) for s in _q(sp))
    if not _q(sp):
        assert any("Quality dropped" in n or "became easy" in n for n in notes)


def test_no_quality_day_before_long():
    sp, _ = _draft(rec=0, blocked=(), tss=400)
    lr = _long(sp)[0]["planned_date"]
    assert not [s for s in _q(sp) if s["planned_date"] == lr - timedelta(days=1)]
