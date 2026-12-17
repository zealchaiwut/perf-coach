"""Unit tests for scripts/ui_qa.py check logic (no browser, no HTTP)."""
import re
from pathlib import Path

from scripts import ui_qa


def item(text="Hello", size=14, fg=(0, 0, 0), bg=(255, 255, 255)):
    return {"text": text, "size": size, "fg": list(fg), "bg": list(bg), "tag": "p"}


def test_clean_item_passes():
    assert ui_qa.check_items([item("Run 5.2 km on 6 Dec")]) == []


def test_flags_loading_text():
    assert ui_qa.check_items([item("Loading…")])


def test_flags_raw_values():
    for t in ("undefined", "NaN km", "null", "None"):
        assert ui_qa.check_items([item(t)]), t


def test_flags_iso_and_us_dates():
    assert ui_qa.check_items([item("2026-12-06")])
    assert ui_qa.check_items([item("12/6/2026")])


def test_flags_snake_case():
    assert ui_qa.check_items([item("long_run_type")])
    assert not ui_qa.check_items([item("Long run")])


def test_flags_small_text():
    assert ui_qa.check_items([item(size=10.5)])
    assert not ui_qa.check_items([item(size=11)])


def test_flags_low_contrast():
    assert ui_qa.check_items([item(fg=(170, 170, 170))])
    assert not ui_qa.check_items([item(fg=(0, 0, 0))])


def test_contrast_ratio_extremes():
    assert round(ui_qa.contrast_ratio((0, 0, 0), (255, 255, 255))) == 21


def test_all_pages_listed_and_makefile_target():
    assert len(ui_qa.PAGES) == 11
    assert set(ui_qa.VIEWPORTS) == {"1440", "390"}
    assert re.search(r"^ui-qa:", (ui_qa.ROOT / "Makefile").read_text(), re.M)
