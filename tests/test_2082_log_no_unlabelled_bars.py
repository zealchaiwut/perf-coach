"""#2082 AC: no unlabelled bar on /v2/training/log."""
import pathlib

JS = (pathlib.Path(__file__).resolve().parent.parent / "frontend/js/v2-training-log.js").read_text()


def _fn(name, nxt):
    a = JS.index("function " + name)
    return JS[a:JS.index("function " + nxt, a)]


def test_week_header_has_no_bar_and_text_label():
    h = _fn("weekBarHtml", "plannedEmptyCard")
    assert "rv-log-wkbar-track" not in h and "wkbar-fill" not in h and "wkbar-tick" not in h
    # #2121: totals are TSS and km only - no target / under / over text.
    assert "target" not in h.lower()
    assert "rv-log-wkbar-ml" not in h and "rv-log-wkbar-under" not in h
    assert "rv-log-wkbar-big" in h and "km</span>" in h  # TSS and km kept


def test_session_row_has_no_share_bar():
    a = JS.index("rv-session-row--race")
    row = JS[a:a + 6000]
    assert "rv-session-sbar" not in row and "rv-session-share-fill" not in row
    assert "rv-session-tss" in row


def test_calendar_keeps_bars_and_adds_legend():
    # #2121: calendar week cell shows only "N TSS · N km"; bars and target legend are gone.
    assert "rv-month-target-bar" not in JS and "Bar = TSS" not in JS
    assert "TSS \\u00b7 " in JS and " km</strong>" in JS
