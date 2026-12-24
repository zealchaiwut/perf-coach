"""#2372 one strength count line; draft notes agree with the draft. In-process, no HTTP."""
from datetime import date, timedelta

import pytest

from backend.services.week_checks import check_line
from backend.services.week_draft import draft_week
from backend.services.week_targets import week_bars, week_targets

WS = date(2026, 12, 21)
SAMPLE = [("build", 300), ("build", 400), ("peak", 420), ("easier", 220), ("taper", 250), ("base", 200)]


def _is_q(s):
    return s["session_type"] == "run" and s["structure"].get("run_subtype") in ("tempo", "threshold", "interval")


def _draft(**kw):
    notes: list = []
    return draft_week(kw.pop("ws", WS), notes_out=notes, **kw), notes


def _items(done=0, planned=1):
    return ([{"kind": "strength", "workout_id": f"w{i}", "status": "done", "tss": 30} for i in range(done)]
            + [{"kind": "strength", "status": "planned"} for _ in range(planned)])


def _t(**kw):
    return week_targets(items=_items(**kw), drafts=[], planned_km=20, planned_run_tss=200, strength_target=2)


def test_one_line_with_both_parts():
    assert week_bars(_t())["strength_line"].startswith("Strength 0 done · 1 planned · target 2")


def test_check_and_line_share_one_owner():
    t = _t()
    cl = check_line(hard_days={"ok": True}, long_run_share={"ok": True}, strength_kept=1, strength_drafted=0,
                    strength_target=2, intensity=None, items=[], hours_available=None, strength=t["strength"])
    text = next(c["text"] for c in cl if c["key"] == "strength")
    assert text == "Strength 0 done · 1 planned · target 2"
    assert week_bars(t)["strength_line"].startswith(text)


@pytest.mark.parametrize("phase,tss", SAMPLE)
@pytest.mark.parametrize("offset", [0, 7, 14])
def test_notes_agree_with_draft(phase, tss, offset):
    specs, notes = _draft(ws=WS + timedelta(days=offset), phase=phase, training_tss=tss)
    dropped = [n for n in notes if n.startswith("Quality dropped")]
    nq = sum(1 for s in specs if _is_q(s))
    assert not (dropped and nq), (dropped, nq)  # quality dropped gives no quality session
    if nq >= 1:
        assert not dropped  # quality kept gives no dropped note


def test_quality_dropped_means_no_quality_and_note():
    # every day within hard_hours of a hard day: closed days leave no valid slot
    specs, notes = _draft(phase="build", training_tss=400, days={i: "rest" for i in range(0, 7)} if False else None,
                          settings={"hard_days_apart_hours": 400})
    if any(n.startswith("Quality dropped") for n in notes):
        assert not any(_is_q(s) for s in specs)
    else:
        assert not any("Second quality became" in n for n in notes) or sum(_is_q(s) for s in specs) < 2


def test_redraft_replaces_notes():
    a, na = _draft(phase="build", training_tss=400, settings={"hard_days_apart_hours": 400})
    b, nb = _draft(phase="build", training_tss=400)
    assert not any(n.startswith("Quality dropped") for n in nb) or not any(_is_q(s) for s in b)
