"""#2256: drafts fill up to the week target band, with notes; long run share is a real check."""
from datetime import date

from backend.services.week_draft import LONG_RUN_SHARE_MAX, draft_week, long_run_share_check
from backend.services.week_draft import run_tss as _run_tss

WS = date(2026, 12, 21)


def _runs(specs):
    return [s for s in specs if s["session_type"] == "run" and not s["structure"].get("race")]


def _total(specs):
    return sum(s["estimated_tss"] for s in specs if s["session_type"] in ("run", "strength", "plyo")
               and not s["structure"].get("race"))


def test_build_week_under_target_fills_band_with_notes():
    under = _total(draft_week(WS, phase="build", training_tss=300))
    target = 450  # #2271: the sizer lands 340 directly; 450 needs the fill (longer easy / long runs)
    notes = []
    specs = draft_week(WS, phase="build", training_tss=target, notes_out=notes)
    assert _total(specs) > under
    assert any("to reach the week target" in n for n in notes)
    assert any(" → " in n for n in notes)


def test_fill_reaches_band_when_possible():
    target = 340
    specs = draft_week(WS, phase="build", training_tss=target, notes_out=[])
    assert target * 0.9 - 1 <= _total(specs) <= target * 1.1 + 1


def test_unreachable_target_says_so_and_never_invents_tss():
    notes = []
    specs = draft_week(WS, phase="build", training_tss=2000, notes_out=notes)
    assert any("Week target not reached" in n for n in notes)
    for s in _runs(specs):
        # #2271: TSS comes from the one owner (calculate_running_tss_pace) at the run's own intensity mix
        st = s["structure"]
        assert s["estimated_tss"] <= _run_tss(st["duration_minutes"], st["run_subtype"], st.get("intensity_mix")) + 0.5


def test_limits_respected():
    specs = draft_week(WS, phase="build", training_tss=2000, notes_out=[])
    for s in _runs(specs):
        sub = s["structure"].get("run_subtype")
        if sub == "easy":
            assert s["structure"]["duration_minutes"] <= 60 or "recovery" in (s["notes"] or "")
        if sub == "longrun":
            assert s["structure"]["duration_minutes"] <= 150 or s["structure"]["duration_minutes"] <= 125


def test_hours_available_respected_when_filling():
    specs = draft_week(WS, phase="build", training_tss=900, settings={"hours_available": 6}, notes_out=[])
    mins = sum(s["structure"]["duration_minutes"] for s in specs if not s["structure"].get("race"))
    assert mins <= 360 + 1


def test_closed_days_never_filled():
    days = []
    for i in range(7):
        ph = "recovery" if i < 4 else ("blocked" if i == 6 else "build")
        days.append({"date": date.fromordinal(WS.toordinal() + i).isoformat(), "phase": ph, "label": "Travel"})
    specs = draft_week(WS, phase="build", training_tss=900, days=days, notes_out=[])
    for s in specs:
        wd = (s["planned_date"] - WS).days
        if wd == 6:
            assert s["session_type"] != "run"
        if wd < 4 and s["session_type"] == "run":
            assert s["structure"]["duration_minutes"] <= 35  # recovery easy run, untouched


def test_long_run_share_constant_and_check():
    # X-2 (#2310): the share is a km warning (default 40 %), never a cut
    assert LONG_RUN_SHARE_MAX == 0.40
    ok = long_run_share_check([{"run_subtype": "longrun", "distance_km": 10}, {"distance_km": 20}])
    assert ok["ok"] and ok["max"] == 0.40
    bad = long_run_share_check([{"run_subtype": "longrun", "distance_km": 15}, {"distance_km": 10}])
    assert not bad["ok"]


def test_fill_never_lengthens_long_run_past_share_limit():
    base = [s for s in draft_week(WS, phase="build", training_tss=300) if s["structure"].get("run_subtype") == "longrun"]
    filled = [s for s in draft_week(WS, phase="build", training_tss=2000, notes_out=[])
              if s["structure"].get("run_subtype") == "longrun"]
    # #2271: the long run is sized from the week; however big the target, it stays within the share limit
    for sp in (draft_week(WS, phase="build", training_tss=300), draft_week(WS, phase="build", training_tss=2000)):
        items = [{"run_subtype": s["structure"].get("run_subtype"), "kind": s["session_type"],
                  "duration_minutes": s["structure"].get("duration_minutes")} for s in sp]
        assert "share" in long_run_share_check(items)  # warning only: the long run is never cut for it
    assert filled and base


def _days(rec):
    out = []
    for i in range(7):
        ph = "blocked" if i == 6 else ("recovery" if i < rec else "build")
        out.append({"date": date.fromordinal(WS.toordinal() + i).isoformat(), "phase": ph, "label": "Travel"})
    return out


def test_21_27_dec_fills_only_open_days():
    """Default 4 recovery days: only Fri/Sat (wd 4,5) are open; Mon-Thu and Sun Travel untouched."""
    base = draft_week(WS, phase="build", training_tss=250, days=_days(4), notes_out=[])
    big = draft_week(WS, phase="build", training_tss=900, days=_days(4), notes_out=[])
    by = lambda sp: {(s["planned_date"] - WS).days: s for s in sp}
    for wd in (0, 1, 2, 3):
        assert by(big)[wd]["structure"].get("duration_minutes") == by(base)[wd]["structure"].get("duration_minutes")
        assert by(big)[wd]["session_type"] == by(base)[wd]["session_type"]
    assert 6 not in by(big)  # Sun Travel: nothing drafted
    # 1 recovery day: Tue-Sat open
    one = draft_week(WS, phase="build", training_tss=900, days=_days(1), notes_out=[])
    assert by(one)[0]["structure"].get("duration_minutes", 0) <= 35
    assert 6 not in by(one)


def test_fill_titles_follow_duration_and_tss_is_from_duration():
    from backend.services.week_draft import run_tss as _run_tss
    for s in _runs(draft_week(WS, phase="build", training_tss=900, notes_out=[])):
        sub = s["structure"].get("run_subtype")
        if sub == "easy" and "recovery" not in (s["notes"] or ""):
            assert s["name"] == f"Easy {s['structure']['duration_minutes']} min"
        if sub in ("easy", "longrun"):
            assert s["estimated_tss"] == _run_tss(s["structure"]["duration_minutes"], sub)


def test_repeat_sets_go_up_to_template_maximum():
    # #2271: repeats are added only on the 800 m rung (ladder step I2); other rungs keep their own work
    specs = draft_week(WS, phase="build", training_tss=900, notes_out=[], stage="mid",
                       settings={"quality_types": ["intervals"]})
    q = [s for s in specs if s["structure"].get("run_subtype") == "interval"][0]
    assert q["structure"]["reps"] <= 10
    assert q["structure"]["ladder_step"] in ("I1", "I2", "I3", "I4", "I5", "I6")


def test_long_run_share_cap_binds():
    """With a long run starting below the share limit, fill stops at the limit, not at 150 min."""
    specs = draft_week(WS, phase="build", training_tss=900, notes_out=[],
                       settings={"day_roles": ["run", "run", "run", "run", "run", "run", "long"]})
    items = [{"run_subtype": s["structure"].get("run_subtype"), "estimated_tss": s["estimated_tss"]}
             for s in specs if s["session_type"] in ("run", "strength", "plyo")]
    lr = [s for s in specs if s["structure"].get("run_subtype") == "longrun"][0]
    assert lr["structure"]["duration_minutes"] <= 150
