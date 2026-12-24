"""#2107: phone Gym tab runs the session sections and writes back sets."""
from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
M = REPO / "frontend" / "js" / "m"


def _r(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_node_logic_tests_pass():
    proc = subprocess.run(["node", "--test", str(REPO / "tests" / "frontend" / "gym-session-2107.test.mjs")],
                          cwd=str(REPO), capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_header_has_round_segment_bar_and_state_line():
    js = _r(M / "gym.js")
    # #2367 (board 17f): segment bar + "round N of M" label; the state line moved into the Outline sheet
    assert "gs-segs" in js and '" of "' in js and "round " in js and "openOutline" in js


def test_runners_per_section_type():
    js = _r(M / "gym.js")
    for needle in ("logHtml", "checklistHtml", "clockHtml", "circuitHtml",
                   "MTimer.intervalSteps", "MTimer.emomSteps", "switchCue"):
        assert needle in js, needle
    assert "navigator.vibrate" in _r(M / "timer.js")  # #2368: the cue (vibrate + beep) lives in the timer engine


def test_rest_timer_has_plus15_and_skip_and_lime():
    js = _r(M / "gym.js")
    assert "+15 s" in js and "Skip" in js and "REST AFTER ROUND" in js
    css = _r(REPO / "frontend" / "css" / "m-gym.css")
    assert "#e4ff52" in css


def test_next_preview_and_old_renderers_removed():
    js = _r(M / "gym.js")
    # #2367: the big tick names what comes next ("next A2 Calf raise"); the old Next card is gone
    assert "nextTxt" in js and '"next "' in js and "nextHtml" not in js
    for dead in ("renderOverview", "paintStraight", "paintHold", "m-set-card"):
        assert dead not in js, dead


def test_no_text_under_11px_in_gym_css():
    import re
    css = _r(REPO / "frontend" / "css" / "m-gym.css")
    for v in re.findall(r"font-size:\s*([\d.]+)px", css):
        assert float(v) >= 11, v


def test_shell_and_sw_load_new_files():
    html = _r(REPO / "frontend" / "pages" / "m-shell.html")
    assert html.index("gym-session.js") < html.index("/js/m/gym.js")
    assert "m-gym.css" in html
    sw = _r(REPO / "frontend" / "sw.js")
    assert "/js/m/gym-session.js" in sw and "/css/m-gym.css" in sw


def test_logged_ticks_reach_session_json_via_sync_op():
    """Acceptance: a queued session_log carries done_* and lands in exercises_json
    (what the desktop drawer reads) with an under-plan set flagged."""
    from backend.services.plan_vs_done import strength_section_summaries
    from types import SimpleNamespace
    planned = SimpleNamespace(session_v2=None, structure={"exercises": [{"name": "Back squat", "sets": 2, "reps": 5, "kg": 70}]})
    done = [{"reps": 5, "kg": 70, "done_reps": 5, "done_kg": 70, "done_at": "x"},
            {"reps": 4, "kg": 70, "done_reps": 4, "done_kg": 70, "done_at": "y"}]
    rows = strength_section_summaries(planned, done)
    assert [r["under_plan"] for r in rows] == [False, True]
    js = _r(M / "gym.js")
    assert "MSync.enqueue" in js and "session_log" in js and "loggedExercises" in js
