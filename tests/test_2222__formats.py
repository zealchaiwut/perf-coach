"""#2222 formats: shared helpers + static contracts (no live HTTP)."""
import re
from pathlib import Path

from backend.services.score_format import display_tss, format_duration_min, format_load_kg, short_race_name
from backend.services.revamp_home import _v4_metrics_line, _v4_item

ROOT = Path(__file__).resolve().parent.parent


def test_tss_whole_number():
    assert display_tss(29.0) == "29 TSS"
    assert display_tss(118.0) == "118 TSS"
    assert display_tss(None) is None


def test_duration_in_minutes():
    assert format_duration_min(2100) == "35 min"
    assert _v4_metrics_line({"duration_min": 35}) == "35 min"
    assert not re.search(r"\b\d+:\d{2}\b", _v4_metrics_line({"distance_km": 5, "duration_min": 35}))


def test_load_one_decimal():
    assert format_load_kg(13.33) == "13.3 kg"


def test_short_race_name_and_next_week_date_label():
    assert short_race_name("Adda Half Marathon 2026") == "Adda 2026"
    assert short_race_name("Bangsaen21") == "Bangsaen21"
    it = _v4_item({"date": "2026-12-24", "tss": 118.0, "name": "x"})
    assert it["date_label"] == "Thu 24 Dec"
    assert it["tss_label"] == "118 TSS"


def test_load_balance_advice_is_separate_span_with_space():
    src = (ROOT / "frontend/js/home-v4-lower.js").read_text()
    assert '+ "</span> " : "") +' in src


def test_drawer_footer_ids_moved_to_more_menu():
    src = (ROOT / "frontend/js/v2-session-drawer.js").read_text()
    assert "V.idsFooter(currentIds())" not in src
    assert "Copy session id" in src


def test_log_week_stats_do_not_wrap():
    assert "flex-wrap: nowrap" in (ROOT / "frontend/css/revamp.css").read_text()
