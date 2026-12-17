"""Issue #1885 — Home daily basics panel wiring (P6-11)."""
from __future__ import annotations

from pathlib import Path




def test_daily_basics_touch_targets_css():
    text = Path("frontend/css/revamp.css").read_text(encoding="utf-8")
    assert "rv-daily-row" in text
    assert "min-height: 44px" in text


def test_revamp_home_payload_includes_daily_basics():
    text = Path("backend/services/revamp_home.py").read_text(encoding="utf-8")
    assert '"daily_basics"' in text
    assert "support_blocks" in text