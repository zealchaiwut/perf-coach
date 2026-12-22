"""#2309 X-1 km first: planned km is the drafting target, run TSS a soft band, strength tracked separately."""
from datetime import date

from backend.services import week_slots
from backend.services.week_checks import check_line
from backend.services.week_draft import draft_week
from backend.services.week_targets import run_tss_check, strength_tss_of, week_targets

WS = date(2026, 12, 21)  # the regression week, Mon 21 – Sun 27 Dec 2026
PACE = 360


def _runs(specs):
    return [s for s in specs if s["session_type"] == "run"]


def _km(specs):
    return sum(week_slots.run_km(s["structure"]["duration_minutes"], s["structure"].get("run_subtype") or "easy",
                                 s["structure"].get("intensity_mix"), PACE) for s in _runs(specs))


def _draft(tss, km, **kw):
    notes = []
    sp = draft_week(WS, phase="build", stage="mid", training_tss=tss, threshold_pace=PACE, planned_km=km,
                    notes_out=notes, **kw)
    return sp, notes


def test_regression_week_reaches_planned_km_and_no_session_cut_by_tss():
    # TSS far below what 22 km needs: the old cap shortened / dropped runs; km-first must not.
    sp, notes = _draft(150, 22)
    assert not any("dropped to fit" in n or "stay within" in n for n in notes)
    km = _km(sp)
    assert abs(km - 22) <= 0.1 * 22 + 1.5
    for s in _runs(sp):  # every run keeps its own TSS (nothing scaled by the week budget)
        st = s["structure"]
        own = week_slots.run_tss(st["duration_minutes"], st.get("run_subtype") or "easy", st.get("intensity_mix"), PACE)
        assert abs(s["estimated_tss"] - own) < 0.6


def test_km_mode_never_shortens_long_run_for_share():
    _, notes = _draft(150, 22)
    assert not any("Long run" in n and "→" in n for n in notes)


def _run_key(sp):
    return [(s["planned_date"], s["name"], s["structure"].get("duration_minutes")) for s in _runs(sp)]


def test_skipped_strength_history_gives_same_run_plan():
    """AC: a user who skipped strength for 4 weeks gets the same run plan as one who did strength."""
    def ctx(missed):
        hist = [{"slot": "strength", "date": f"2026-12-{d:02d}", "rpe": None if missed else 6, "planned_rpe": 6,
                 "cut_short": False, "missed": missed, "downgraded": False, "minutes": 40} for d in (1, 8, 15, 18)]
        from backend.services import athlete_profile as ap
        th = {"cp": {"value": 297}, "threshold_pace": {"value": 360}}
        prof = {"thresholds": th, "zones": ap.build_zones(297, 360), "history": {"longest_run_4w": {"minutes": 146}},
                "strength": {}, "inputs": {"checkin": None, "pain_flags": []}}
        return {"today": date(2026, 12, 14), "profile": prof, "ladder_state": {"intervals": "I3", "threshold": "T3"},
                "history": hist, "tsb": None, "current_week": False}

    did, skipped = ctx(False), ctx(True)
    a, _ = _draft(300, 40, layer2=did)
    b, _ = _draft(300, 40, layer2=skipped)
    assert _run_key(a) == _run_key(b)


def test_strength_tss_does_not_size_runs(monkeypatch):
    from backend.services import week_draft
    base, _ = _draft(300, 40)
    _orig = week_draft.template_slots.fallback_strength_spec
    monkeypatch.setattr(week_draft.template_slots, "fallback_strength_spec", lambda v: {**_orig(v), "target_tss": 90})
    heavy, _ = _draft(300, 40)
    assert _run_key(base) == _run_key(heavy)


# --- band warning ---
def test_band_warns_outside_and_ok_inside():
    assert run_tss_check(100, 100)["ok"]
    assert run_tss_check(120, 100)["ok"] and run_tss_check(80, 100)["ok"]
    over = run_tss_check(121, 100)
    assert not over["ok"] and "over the band" in over["text"]
    under = run_tss_check(79, 100)
    assert not under["ok"] and "under the band" in under["text"]


def test_band_is_per_user_setting():
    assert run_tss_check(125, 100, 0.30)["ok"]
    t = week_targets(items=[], drafts=[{"kind": "run", "estimated_tss": 130}], planned_km=20, planned_run_tss=100,
                     strength_target=2, settings={"run_tss_band_pct": 0.5})
    assert t["run_tss"]["check"]["ok"] and t["run_tss"]["band"]["pct"] == 0.5


def test_band_warning_in_check_line_does_not_touch_sessions():
    sp, _ = _draft(150, 22)
    before = [(s["planned_date"], s["estimated_tss"]) for s in sp]
    chk = run_tss_check(500, 100)
    line = check_line(hard_days={"ok": True}, long_run_share={"ok": True}, strength_kept=0, strength_drafted=0,
                      strength_target=2, intensity=None, items=[], hours_available=None, run_tss=chk)
    assert any(c["key"] == "run_tss" and not c["ok"] for c in line)
    assert before == [(s["planned_date"], s["estimated_tss"]) for s in sp]


def test_week_targets_payload_shape_and_strength_separate():
    items = [
        {"kind": "run", "workout_id": "w1", "tss": 50, "distance_km": 8, "status": "done"},
        {"kind": "strength", "workout_id": "w2", "tss": None, "session_effort": 6, "duration_min": 45, "status": "done"},
    ]
    t = week_targets(items=items, drafts=[{"kind": "run", "estimated_tss": 40, "distance_km": 6}], planned_km=22,
                     planned_run_tss=100, strength_target=2)
    assert t["run_km"] == {"target": 22, "done": 8.0, "planned": 0.0, "draft": 6.0}
    assert t["run_tss"]["done"] == 50 and t["run_tss"]["draft"] == 40
    assert t["strength"]["target_count"] == 2 and t["strength"]["done_count"] == 1
    assert t["strength"]["gym_load"] == 27 and t["strength"]["gym_load_estimated"]
    assert t["run_tss"]["done"] + t["run_tss"]["draft"] == 90  # gym load is not in run TSS


def test_strength_estimate_marked_only_when_missing():
    assert strength_tss_of({"tss": 40}) == (40.0, False)
    assert strength_tss_of({"tss": None, "session_effort": 5, "duration_min": 60}) == (25.0, True)
