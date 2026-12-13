"""Prompt 1 — Home mock parity (display-only)."""
from pathlib import Path

HOME_JS = ""  # #2155: v2-home.js removed
HOME_HTML = Path("frontend/pages/v2-home.html").read_text(encoding="utf-8")
NAV_JS = Path("frontend/js/v2-nav.js").read_text(encoding="utf-8")
CSS = Path("frontend/css/revamp.css").read_text(encoding="utf-8")
















def test_sync_gear_is_in_nav():
    assert 'id="rv-sync-gear"' in NAV_JS
    assert "rv-sync-gear" in CSS


