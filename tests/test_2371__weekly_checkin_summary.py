"""#2371 — weekly check-in: readable units, plan numbers, step names, current step, This week title."""
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest

from backend.services import weekly_checkin as wc
from backend.services.score_format import format_duration_hms, format_duration_min

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "frontend/pages/v2-weekly-check-in.html").read_text()
JS = (ROOT / "frontend/js/v2-weekly-check-in.js").read_text()


def test_durations_use_shared_formatter():
    assert format_duration_hms(8416) == "2:20:16"
    assert format_duration_hms(95) == "1:35"
    assert format_duration_min(2100) == "35 min"
    assert format_duration_hms(None) is None


def test_missing_values_have_no_display():
    f = wc.na_val(None, unit="seconds", display="x")
    assert f["status"] == wc.NA and f["display"] is None
    assert wc.display_weight_kg(None) is None
    assert wc.display_sessions(None, 1) is None
    assert wc.display_sessions(3, None) is None


def test_weight_one_decimal():
    assert wc.display_weight_kg(90.07) == "90.1 kg"
    assert wc.display_weight_kg(90) == "90.0 kg"


def test_sessions_done_planned():
    assert wc.display_sessions(3, 1) == "3 done · 1 planned"
    assert wc.display_sessions(0, 0) == "0 done · 0 planned"


FULL = {"feet": 0, "bed_bucket": "3-4", "motivation": "ok"}


def test_current_step_first_not_done():
    open_change = [{"status": "not_yet"}]
    done_change = [{"status": "done"}, {"status": "partly"}]
    assert wc.current_step(open_change, FULL) == 1
    assert wc.current_step(done_change, {**FULL, "feet": None}) == 3
    assert wc.current_step([], {"feet": None, "bed_bucket": None, "motivation": None}) == 3
    assert wc.current_step(done_change, FULL) == 4
    assert wc.current_step([], FULL) == 4


def test_step_names_match_cards():
    # #2391: the page shows three steps; names come from the backend (checkin_steps.STEPS)
    from backend.services.checkin_steps import STEPS
    for s in STEPS:
        assert f"{s['n']} {s['name']}" in HTML


def test_this_week_title():
    assert wc.next_week_title(date(2026, 12, 21), date(2026, 12, 24)) == "This week"
    assert wc.next_week_title(date(2026, 12, 21), date(2026, 12, 21)) == "This week"
    assert wc.next_week_title(date(2026, 12, 28), date(2026, 12, 24)) == "Next week"


def test_prompt_text_unchanged_and_closed():
    stub = wc.build_prompt_preview_stub(
        None, None,
        {"week_tss": wc.na_val(10), "sessions_done": wc.na_val(3), "sessions_planned": wc.na_val(1)},
        [], None, date(2026, 12, 24),
    )
    assert "prompt_version:" in stub and "RULES:" in stub  # copied text keeps them
    assert "Sessions: 3 done · 1 planned" in stub
    assert "<details class=\"wci-prompt-text\">" in JS and "wci-prompt-ver" not in JS
    assert "state.prompt_preview" in JS  # copy button still uses the full text


def test_node_unit_tests():
    if not shutil.which("node"):
        pytest.skip("node missing")
    r = subprocess.run(["node", str(ROOT / "tests/frontend/wci-format-2371.test.mjs")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
