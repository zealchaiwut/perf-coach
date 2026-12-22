"""#2328: season polish - amber checks chip, races card wrapping, gap labels."""
from pathlib import Path

CSS = Path("frontend/css/v3.css").read_text()
JS = Path("frontend/js/v3-season.js").read_text()


def _tail():
    return CSS[CSS.index("#2328 Season polish"):]


def test_checks_chip_amber_and_below_card_label_size():
    t = _tail()
    chip = t[t.index(".v3-checks-chip"):].split("}")[0]
    assert "--rv-warn-bg" in chip and "--rv-warn-ink" in chip
    assert "appearance: none" in chip
    assert "font-size: 11px" in chip  # card label is 12px
    lst = t[t.index(".v3-checks-list {"):].split("}")[0]
    assert "list-style: none" in lst and "font-size: 11px" in lst


def test_races_card_wraps_and_toggle_not_clipped():
    t = _tail()
    assert "-webkit-line-clamp: 2" in t
    assert "white-space: nowrap" in t[t.index(".v3-tgl {"):].split("}")[0]
    assert "flex-wrap: wrap" in t[t.index(".v3-rl-meta {"):].split("}")[0]


def test_earlier_row_collapsed_by_default():
    assert "pastOpen" in JS
    assert "pastOpen: true" not in JS and "pastOpen = true" not in JS


def test_gap_labels_use_date_only_and_three_rows():
    assert "rowEnd = [-1e9, -1e9, -1e9]" in JS
    assert 'p.line1 = fmtDay(res.date);' in JS
    assert 'kmLabel(res.distance_km) + " · " + (asMarathon' in JS
