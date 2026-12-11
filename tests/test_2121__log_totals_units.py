"""#2121 — Log tab: week totals TSS+km only, TSS units, note line, skeleton."""
import pathlib

R = pathlib.Path(__file__).resolve().parent.parent
JS = (R / "frontend/js/v2-training-log.js").read_text()
CSS = (R / "frontend/css/revamp.css").read_text()


def test_wkbar_ml_and_under_deleted():
    assert "rv-log-wkbar-ml" not in JS and "rv-log-wkbar-ml" not in CSS
    assert "rv-log-wkbar-under" not in JS and "rv-log-wkbar-under" not in CSS
    assert " target \\u00b7" not in JS and "' over'" not in JS


def test_session_tss_has_unit():
    assert 'rv-session-tss-unit">TSS' in JS
    assert "needs RPE" in JS
    assert "TSS" in (R / "frontend/js/v2-session-drawer.js").read_text()
    assert 'Math.round(primary.estimated_tss) + " TSS"' in (R / "frontend/js/v2-home.js").read_text()


def test_badge_replaced_by_note_line():
    assert "MATCHED COACH PLAN" not in JS
    assert "counts for " in JS and "(coach)" in JS


def test_loading_skeleton_before_empty_message():
    assert JS.index("state.listReady") < JS.index("No sessions match these filters")
    assert "Loading sessions" in JS


def test_list_api_returns_sets_summary():
    assert '"sets_summary"' in (R / "backend/main.py").read_text()
