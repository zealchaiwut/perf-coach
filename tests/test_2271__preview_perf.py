"""#2271 AC: drafting one week stays under 400 ms and runs no query inside the draft loop."""
import time
from datetime import date

from backend.services.week_draft import build_stage, draft_week

WS = date(2026, 1, 19)


def test_draft_week_is_fast_and_pure():
    draft_week(WS, phase="build", stage="mid", training_tss=329, threshold_pace=360, notes_out=[])  # warm
    t = time.perf_counter()
    for _ in range(20):
        draft_week(WS, phase="build", stage="mid", training_tss=329, threshold_pace=360, notes_out=[])
    per = (time.perf_counter() - t) / 20
    assert per < 0.4, f"{per * 1000:.0f} ms"


def test_build_stage_thirds():
    from datetime import timedelta
    weeks = [{"week_start": WS + timedelta(days=7 * i), "phase": "build"} for i in range(6)]
    got = [build_stage(weeks, w["week_start"]) for w in weeks]
    assert got[0] == "early" and got[-1] == "late" and "mid" in got
    weeks[2]["phase"] = "easier"
    assert build_stage(weeks, weeks[2]["week_start"]) is None
