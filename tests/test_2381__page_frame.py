"""#2381 acceptance criteria: one page frame, one subtitle, no raw names."""
import re
from datetime import date
from pathlib import Path

from backend.services import page_frame as pf

ROOT = Path(__file__).resolve().parents[1]
PAGES = ["v2-home", "v2-season-road", "v2-training-plan", "v2-training-log", "v2-training-trends",
         "v2-performance", "v2-weekly-check-in", "v2-settings"]
FRAME_PAGES = [p for p in PAGES if p != "v2-home"]


def _html(name):
    return (ROOT / "frontend/pages" / f"{name}.html").read_text()


def test_subtitle_is_date_and_phase():
    assert pf.subtitle(date(2026, 12, 24), "peak_hold") == "Thu 24 Dec · Peak hold"
    assert pf.subtitle(date(2026, 12, 24), None) == "Thu 24 Dec"


def test_phase_never_shows_enum_value():
    assert "_" not in pf.phase_words("base_build") and pf.phase_words("") is None


def test_every_main_page_uses_the_shared_subtitle():
    for p in FRAME_PAGES:
        h = _html(p)
        assert "data-page-subtitle" in h, p
        assert "/js/page-frame.js" in h, p


def test_no_page_script_overwrites_subtitle_with_race_countdown():
    for f in ("v2-training-log.js", "v2-training-plan.js", "v2-performance.js", "v3-season.js", "v2-season-road.js"):
        src = (ROOT / "frontend/js" / f).read_text()
        assert "sr-subtitle" not in src
    log = (ROOT / "frontend/js/v2-training-log.js").read_text()
    assert "days to ' + r.name" not in log


def test_performance_has_same_toolbar_card_with_sync_status():
    h = _html("v2-performance")
    assert 'class="rv-card rv-toolbar-card"' in h and 'id="v2-sync-toolbar"' in h and "v2-sync-toolbar.js" in h


def test_page_frame_endpoint_in_process(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.main import app
    assert TestClient(app).get("/api/page-frame").status_code == 401


def test_visible_text_has_no_raw_enum_or_snake_case():
    """Static page text (outside script/style/attributes) has no snake_case words."""
    for p in PAGES:
        h = re.sub(r"<(script|style)\b.*?</\1>", "", _html(p), flags=re.S)
        h = re.sub(r"<!--.*?-->", "", h, flags=re.S)
        text = re.sub(r"<[^>]+>", " ", h)
        bad = re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", text)
        assert not bad, (p, bad[:5])
