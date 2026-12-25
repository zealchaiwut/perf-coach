"""Issue #2069: Season gap chart readability, load plan labels, done-vs-planned."""
import re
from datetime import date
from pathlib import Path

from backend.services import season_overview as so

REPO = Path(__file__).resolve().parents[1]
JS = (REPO / "frontend/js/v3-season.js").read_text()
CSS = (REPO / "frontend/css/v3.css").read_text()


STRIP = (REPO / "frontend/js/v3-season-strip.js").read_text()  # #2279: renderPlanChart is the shared component


def _fn(name):
    src = STRIP if name == "renderPlanChart" else JS
    i = src.index("function " + name)
    j = src.find("\n  function ", i + 10)
    return src[i:j if j != -1 else len(src)]


def test_gap_chart_labels_at_least_11px():
    for name in ("renderGapChart", "renderPlanChart", "renderTimeline"):
        try:
            body = _fn(name)
        except ValueError:
            continue
        for m in re.findall(r'font-size="([\d.]+)"', body):
            assert float(m) >= 11, (name, m)


def test_gap_chart_clips_line_and_has_one_label_per_result_two_rows():
    assert 'clipPath id="v3-gap-plot"' in JS
    assert 'clip-path="url(#v3-gap-plot)"' in JS
    assert "rowEnd = [-1e9, -1e9]" in JS
    assert 'text-anchor="start">' in JS and "(x1 + 14)" in JS  # forecast beside band


def test_gap_chart_height_fits_content():
    assert "min-height: 460px" not in CSS.split(".v3-gap-svg")[1].split("\n")[0]
    assert "@@H@@" in JS


def test_apply_to_training_is_lime():
    assert 'class="rv-btn rv-btn--lime" id="v3-apply-plan"' in JS  # #2378: shared lime class
    RCSS = (REPO / "frontend/css/revamp.css").read_text()
    assert ".rv-btn--lime" in RCSS and "#e4ff52" in RCSS


def test_past_races_toggle_removed_history_tab():
    assert 'id="v3-past-races"' not in JS
    assert 'id="v3-earlier"' not in JS  # #2336: the Earlier fold is replaced by the History tab
    assert 'data-race-tab' in JS


def test_done_marker_in_plan_chart():
    body = _fn("renderPlanChart")
    assert "PAST" in body and "PLAN AHEAD" in body and "THIS WEEK" in body
    assert "done of" in body and "#0F4C81" in body and "TODAY" in body


class _Q:
    def filter(self, *a): return self
    def all(self): return [(date(2026, 11, 30), 200.0), (date(2026, 12, 2), 145.0), (date(2026, 12, 7), 50.0)]


class _Db:
    def query(self, *a): return _Q()


def test_done_tss_summed_per_week():
    weeks = [{"week_start": date(2026, 11, 30)}, {"week_start": date(2026, 12, 7)}, {"week_start": date(2027, 1, 4)}]
    out = so._done_tss_by_week(_Db(), None, weeks, date(2026, 12, 8))
    assert out == {"2026-11-30": 345, "2026-12-07": 50}
