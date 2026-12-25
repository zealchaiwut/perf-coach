"""#2070 — Status: one Queue action, strength anchors, layout, chart labels."""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PERF = (REPO / "frontend/js/v2-performance.js").read_text(encoding="utf-8")
CSS = (REPO / "frontend/css/revamp.css").read_text(encoding="utf-8")
LOG = (REPO / "frontend/js/v2-training-log.js").read_text(encoding="utf-8")


def test_single_queue_action_in_work_on_card():
    assert PERF.count("data-queue-focus>Add to next week") == 1  # #2390 label
    detail = PERF.split("function renderDetailsState")[1].split("function renderAxisDetails")[0]
    assert "data-queue-focus" not in detail


def test_radar_card_fills_height():
    assert "rv-perf-status-radar-col [data-perf-radar] { flex: 0 0 auto; display: flex; flex-direction: column;"  # #2087 in CSS


def test_anchor_target_one_line_and_format():
    assert "overflow: visible" in CSS.split("/* #2390")[1]  # #2390: rows never scroll
    # #2390: board 26d drops the factor/basis line; the row shows best, target and a bar.
    assert "× →" not in PERF


def test_anchor_log_a_lift_link_opens_editor():
    assert "Log a lift" in PERF
    assert "log=strength" in PERF
    assert "=== 'strength'" in LOG and "V2StrengthDrawer.openEdit(null)" in LOG


def test_detail_chart_labels_11px_first_last():
    seg = PERF.split("function historySpark")[1].split("function renderFocusStrip")[0]
    assert "rv-spark-axis" in seg and "rv-spark-y" in seg  # #2390: 12px sizes now live in CSS
    assert "font-size=\"11\"" not in seg
    assert "4 wk" not in seg and ">Now<" not in seg
