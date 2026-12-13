"""#2152 K-5: Daily check-in card. Payload shaping + static contracts, in-process only."""
import re
from datetime import date
from pathlib import Path

from backend.services.home_kpi_lines import checkin_card_payload

JS = Path("frontend/js/home-v4-checkin.js").read_text()
HTML = Path("frontend/pages/v2-home.html").read_text()
DAYS = Path("frontend/js/home-v4-days.js").read_text()


def test_trend_is_last_14_days_and_weekly_change_formatted():
    today = date(2026, 12, 12)
    rows = [(date.fromordinal(today.toordinal() - i), 68.0 + i * 0.1) for i in range(20)]
    c = checkin_card_payload({"stats": {"weekly_rate_kg": -0.4}, "steps": 8214}, rows, {"available": True, "completed": False}, today)
    assert len(c["trend14"]) == 14 and c["trend14"][-1]["date"] == "2026-12-12"
    assert c["weekly_change"] == "−0.4 kg" and c["steps_label"] == "8,214" and c["weekly_due"] is True


def test_empty_and_completed():
    c = checkin_card_payload({}, [], {"available": True, "completed": True}, date(2026, 12, 12))
    assert c["trend14"] == [] and c["weekly_change"] is None and c["steps_label"] is None and c["weekly_due"] is False


def test_page_wiring_and_rules():
    assert "home-v4-checkin.js" in HTML and 'id="checkin"' in HTML
    assert "600" in JS and "/api/body-log" in JS
    assert not re.search(r"Math\.(round|floor|ceil)|\b(alert|confirm|prompt)\(", JS)
    assert "/api/body-log" not in DAYS  # one state object, one writer
