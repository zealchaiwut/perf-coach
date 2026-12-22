"""#2292 AC: a base week drafts run_count runs totalling the Z2 target ±5 %, strides on the set number of
runs, the set number of strength sessions; no quality unless opted in; golden tests for two users."""
from datetime import date

import pytest

from backend.services import intensity_mix
from backend.services.week_draft import draft_week, split_base_minutes

WS = date(2027, 3, 29)  # Monday
PACE = 330


def _t(run_count=5, z2=240, strides=2, strength=2, **kw):
    return {"run_count": run_count, "z2_minutes": z2, "strides_sessions": strides, "strength_sessions": strength,
            "kind": "build", "week_no": 3, "weeks_total": 7, **kw}


def _draft(targets, **kw):
    notes: list = []
    specs = draft_week(WS, phase="base", target_tss=200, training_tss=200, threshold_pace=PACE, notes_out=notes,
                       base_week=targets, **kw)
    return specs, notes


def _runs(specs):
    return [s for s in specs if s["session_type"] == "run"]


def _strength(specs):
    return [s for s in specs if s["session_type"] == "strength"]


@pytest.mark.parametrize("run_count,z2,strides,strength", [(5, 240, 2, 2), (4, 150, 1, 2), (6, 300, 2, 3), (3, 120, 0, 1)])
def test_ac1_exact_runs_minutes_strides_strength(run_count, z2, strides, strength):
    specs, _ = _draft(_t(run_count, z2, strides, strength), settings={"hours_available": 20})
    runs = _runs(specs)
    assert len(runs) == run_count
    total = sum(r["structure"]["duration_minutes"] for r in runs)
    assert abs(total - z2) <= 0.05 * z2
    assert sum(1 for r in runs if (r["structure"] or {}).get("variant") == "easy_strides") == strides
    assert len(_strength(specs)) == strength


def test_one_longer_run_about_quarter_to_third():
    mins = split_base_minutes(240, 5)
    assert sum(mins) == 240 and len(mins) == 5
    assert 0.25 <= mins[0] / 240 <= 0.30
    assert max(mins[1:]) - min(mins[1:]) <= 1


def test_long_run_capped_by_recent_longest_plus_10pct():
    mins = split_base_minutes(300, 5, recent_longest=60)
    assert mins[0] <= 66 and sum(mins) == 300


def test_no_quality_by_default_and_mix_is_92_6_2():
    specs, _ = _draft(_t(), settings={"hours_available": 20})
    assert not [s for s in specs if (s["structure"] or {}).get("slot") in ("threshold", "intervals", "race_pace")]
    assert intensity_mix.target_for("base") == {"z1": 92, "z2": 6, "z3": 2}


def test_quality_only_when_opted_in():
    specs, _ = _draft(_t(), settings={"base_allow_quality": True, "hours_available": 20})
    q = [s for s in specs if (s["structure"] or {}).get("slot") in ("threshold", "intervals")]
    assert len(q) == 1


def test_recovery_week_variant_and_no_strides_no_quality():
    specs, _ = _draft(_t(3, 120, 2, 1, kind="recovery"), settings={"base_allow_quality": True, "hours_available": 20})
    runs = _runs(specs)
    assert not any((r["structure"] or {}).get("variant") == "easy_strides" for r in runs)
    assert not [s for s in specs if (s["structure"] or {}).get("slot") in ("threshold", "intervals")]


def test_why_reads_base_week_n_of_m():
    specs, _ = _draft(_t())
    assert all("Base week 3 of 7 · Z2 target 240 min" in (s["structure"].get("why") or s["structure"].get("base_why"))
               for s in _runs(specs) + _strength(specs))


def test_strength_alternates_a_b_with_base_sets():
    specs, _ = _draft(_t(), settings={"hours_available": 20})
    st = sorted(_strength(specs), key=lambda s: s["planned_date"])
    assert [s["structure"]["variant"] for s in st] == ["A_lower", "B_upper_core"]
    from backend.services import session_builder as sb
    base = sb.build_strength("A_lower", "base")["sections"][0]["exercises"][0]["sets"]
    build = sb.build_strength("A_lower", "build")["sections"][0]["exercises"][0]["sets"]
    assert len(base) > len(build)


def test_rest_and_blocked_days_respected():
    days = [{"date": (WS.replace(day=29 + i) if i < 3 else date(2027, 4, i - 2)).isoformat(), "phase": "base"} for i in range(7)]
    days[1]["phase"] = "blocked"
    specs, _ = _draft(_t(), days=days, rest_days=[6], settings={"hours_available": 20})
    dates = {s["planned_date"] for s in specs if s["session_type"] in ("run", "strength")}
    assert date(2027, 3, 30) not in dates and date(2027, 4, 4) not in dates


def test_hours_available_still_caps():
    specs, _ = _draft(_t(), settings={"hours_available": 3})
    assert sum(s["structure"]["duration_minutes"] for s in specs) <= 3 * 60 + 1
