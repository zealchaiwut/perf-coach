"""#2065 phone app: Week from today, Gym next strength session, Log = review queue."""
from __future__ import annotations

import subprocess
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
M = REPO / "frontend" / "js" / "m"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_format_helpers_node_harness():
    proc = subprocess.run(["node", "--test", str(REPO / "tests" / "js" / "test_m_format.mjs")],
                          cwd=str(REPO), capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_week_uses_shared_helpers_not_iso_or_missed_next():
    src = _read(M / "week.js")
    assert "MFormat.weekDays" in src or "F.weekDays" in src
    assert "filter(function (s) { return !s.done; })[0]" not in src


def test_gym_picks_next_strength_and_formats_dates():
    src = _read(M / "gym.js")
    assert "nextStrength" in src
    assert "(s.planned_date || s.date || \"\")" not in src  # raw ISO list removed


def test_log_is_review_queue_with_empty_state():
    src = _read(M / "review.js")
    assert "review_queue" in src and "All reviewed" in src


def test_shell_loads_format_before_screens():
    html = _read(REPO / "frontend" / "pages" / "m-shell.html")
    assert html.index("/js/m/format.js") < html.index("/js/m/week.js")
    assert "/js/m/format.js" in _read(REPO / "frontend" / "sw.js")


def test_nav_labels_12px_and_48px_taps():
    css = _read(REPO / "frontend" / "css" / "v3.css")
    assert "m-tabbar a" in css and "font-size: 12px" in css and "min-height: 48px" in css


def test_bundle_carries_review_queue_same_as_endpoint():
    from backend.services import mobile_bundle, review_queue
    assert mobile_bundle.review_queue is review_queue.review_queue
    import inspect
    from backend import main
    assert "review_queue" in inspect.getsource(main.get_review_queue)
