"""#2132 Log list rows: one right group (pills + TSS, 12px gap), fixed TSS column, skipped text link. Static, no HTTP."""
import pathlib, re

ROOT = pathlib.Path(__file__).resolve().parent.parent
JS = (ROOT / "frontend/js/v2-training-log.js").read_text()
CSS = (ROOT / "frontend/css/revamp.css").read_text()


def test_row_has_single_right_group_with_pills_then_tss():
    assert "rv-session-right" in JS
    m = re.search(r"rv-session-right\">' \+ strPill \+ feel \+ tssBlock", JS)
    assert m, "pills (type, RPE) must precede the TSS inside one group"


def test_group_gap_is_12px_and_right_aligned():
    blk = re.findall(r"\.rv-training-page \.rv-session-right \{([^}]*)\}", CSS)[-1]
    assert "gap: 12px" in blk and "justify-content: flex-end" in blk


def test_row_grid_has_no_fixed_gap_column():
    blk = re.search(r"\.rv-training-page \.rv-session-row \{([^}]*)\}", CSS).group(1)
    assert "56px minmax(0, 1fr) auto;" in blk


def test_tss_column_fixed_width_tabular():
    blk = re.search(r"\.rv-session-right \.rv-session-tss-block \{([^}]*)\}", CSS).group(1)
    assert "width: 96px" in blk and "tabular-nums" in blk


def test_strength_rows_get_strength_type_pill_and_keep_needs_rpe():
    assert "rv-tag-pill--strength" in JS and ">Strength<" in JS
    assert "needs RPE" in JS


def test_skipped_is_quiet_text_link_with_show():
    assert "skipped \\u00b7 " in JS and "'hide' : 'show'" in JS
    blk = re.search(r"\.rv-week-skipped \.rv-week-plan-link \{([^}]*)\}", CSS).group(1)
    assert "border: 0" in blk and "underline" in blk
