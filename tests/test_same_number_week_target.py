"""#2252 — one week target: Week board payload, bar/marker JS, season overview, load-plan agree."""
from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from backend.services import week_view as wv
from backend.services import v3_load_plan as v3

ROOT = Path(__file__).resolve().parents[1]
BOARD_JS = (ROOT / "frontend" / "js" / "v2-plan-week-board.js").read_text(encoding="utf-8")


def test_card_bar_marker_share_one_field():
    """Card, bar and marker all use `plan`, which is wl.target_tss alone (no + race)."""
    assert "var plan = target;" in BOARD_JS
    assert "target + raceTss" not in BOARD_JS
    assert "+ race ' + raceTss" in BOARD_JS  # race shown as its own labelled segment


def test_far_week_message_and_phase_label_in_board():
    assert "Sessions are drafted week by week. Press Draft the week to plan this one now." in BOARD_JS
    assert "wl.phase_label" in BOARD_JS


def test_assemble_week_target_is_applied_target_and_phase_label():
    row = SimpleNamespace(training_tss=269.4, phase="recovery", phase_label="Recovery Mon–Thu · Build Fri–Sat · Travel Sun")
    wk = wv._assemble_week(
        ws=date(2026, 12, 21), we=date(2026, 12, 27), today=date(2026, 12, 21),
        workouts=[], planned_rows=[], planned_tss_training=0, race_items=[],
        target_tss_val=int(round(row.training_tss)), phase_label=row.phase, phase_text=row.phase_label,
    )
    assert wk["target_tss"] == 269
    assert wk["phase_label"].startswith("Recovery Mon")


def test_weekly_target_and_load_plan_week_agree():
    applied = SimpleNamespace(
        week_start=date(2026, 12, 21), phase="build", training_tss=269.0, race_tss=0.0,
        target_tss=269.0, planned_km=22.0, ctl_end=50.0, phase_label="Build",
    )

    class Q:
        def filter(self, *a, **k): return self
        def first(self): return applied

    class S:
        def query(self, *_): return Q()

    uid = uuid.uuid4()
    wt = v3.weekly_target(S(), uid, date(2026, 12, 21))
    lp = v3.week_from_applied(S(), uid, date(2026, 12, 21))
    assert wt["target_tss"] == int(round(lp["training_tss"])) == 269
    assert wt["phase_label"] == "Build"
