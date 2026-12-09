"""#2087: legend under the radar, radar fills its column, text >= 11px rendered."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = (ROOT / "frontend/css/revamp.css").read_text()
SVG = (ROOT / "backend/services/radar_svg.py").read_text()


def test_radar_host_stacks_legend_below():
    m = re.search(r"\[data-perf-radar\] \{ flex: 0 0 auto; display: flex; flex-direction: column;[^}]*\}", CSS)
    assert m, "radar host must be a column so legend sits below"
    assert "align-items: center" not in m.group(0)


def test_radar_column_width_up_to_420():
    m = re.search(r"rv-perf-status-radar-col \[data-perf-radar\] \{\s*max-width: (\d+)px", CSS)
    assert m and int(m.group(1)) == 420


def test_legend_12px_in_status_card():
    assert re.search(r"rv-perf-status-radar-col \.perf-radar-legend \{ font-size: 12px", CSS)


def test_svg_text_scales_to_at_least_11px_at_420():
    # viewBox width 640 rendered at 420px -> scale 0.656
    scale = 420 / 640
    sizes = [int(x) for x in re.findall(r'font-size="(\d+)"', SVG)]
    assert sizes and min(sizes) * scale >= 11
