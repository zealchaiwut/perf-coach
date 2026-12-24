"""#2374 Trends charts: EF outlier rule (backend owner) + chart static contracts."""
from pathlib import Path

from backend.services.aerobic_efficiency import mark_ef_outliers

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/js/v2-training-trends.js").read_text()
HTML = (ROOT / "frontend/pages/v2-training-trends.html").read_text()


def pt(ef, power=200.0, hr=140.0, wk="2027-03-01"):
    return {"week_start": wk, "efficiency_factor": ef, "_power": power, "_hr": hr}


def flags(series):
    return [p["ef_outlier"] for p in series["outdoor"]]


def test_normal_data_no_outliers():
    s = mark_ef_outliers({"treadmill": [], "outdoor": [pt(1.4), pt(1.45), pt(1.38), pt(1.5)]})
    assert flags(s) == [False] * 4


def test_one_outlier_flagged_with_note_only():
    s = mark_ef_outliers({"treadmill": [], "outdoor": [pt(1.0), pt(1.05), pt(2.37), pt(0.98)]})
    assert flags(s) == [False, False, True, False]
    note = s["outdoor"][2]["ef_note"]
    assert "2.37" in note and "Likely cause" not in note  # data shows no cause


def test_cause_named_only_when_data_shows_it():
    s = mark_ef_outliers({"treadmill": [], "outdoor": [pt(1.0), pt(1.05), pt(3.5, power=520.0), pt(0.98)]})
    assert "Likely cause: average power" in s["outdoor"][2]["ef_note"]


def test_few_points_never_flagged():
    s = mark_ef_outliers({"treadmill": [], "outdoor": [pt(1.4), pt(9.0)]})
    assert flags(s) == [False, False]


def test_all_equal_no_outliers():
    s = mark_ef_outliers({"treadmill": [pt(1.4)], "outdoor": [pt(1.4), pt(1.4), pt(1.4)]})
    assert flags(s) == [False] * 3 and not s["treadmill"][0]["ef_outlier"]


def test_median_spans_both_environments_and_private_keys_dropped():
    s = mark_ef_outliers({"treadmill": [pt(1.4), pt(1.4)], "outdoor": [pt(1.4), pt(0.3)]})
    assert s["outdoor"][1]["ef_outlier"] is True
    assert "_power" not in s["outdoor"][0]


def test_sparkline_fills_card_uniform_stroke_and_labels():
    assert 'vector-effect="non-scaling-stroke"' in JS
    assert "data-spark-first" in JS and "data-spark-last" in JS


def test_charts_have_text_summaries_and_outlier_hollow_points():
    assert JS.count("<svg") == JS.count('role="img"')
    assert "ef_outlier" in JS and 'fill="#fff"' in JS


def test_axis_text_not_scaled_below_12px():
    assert "font-size=\"11\"" not in JS
    assert "fontPx" in JS


def test_trends_top_bar_has_sync_toolbar_like_week_and_log():
    assert 'id="v2-sync-toolbar"' in HTML
    assert "/js/lib/v2-sync-toolbar.js" in HTML


def test_sparkline_y_rounding_keeps_points_inside_viewbox():
    # precedence bug guard: the *10 must wrap the whole expression
    assert "Math.round(((H - 6) - (v - min) / span * (H - 12)) * 10) / 10" in JS
