"""#2381: backend duration text follows the ticket rule (45 min / 1 h 05)."""
from backend.utils.duration import format_duration, format_hours


def test_rule():
    assert format_duration(45) == "45 min"
    assert format_duration(65) == "1 h 05"
    assert format_duration(59.6) == "1 h 00"
    assert format_hours(2.37) == "2 h 22"
    assert format_hours(0.75) == "45 min"
    assert format_hours(None) is None


def test_week_checks_text():
    from backend.services.week_checks import _hours_check
    r = _hours_check([{"duration_min": 142}], 4)
    assert r["text"] == "2 h 22 of 4 h 00 planned"


def test_build_preview_text(monkeypatch):
    from types import SimpleNamespace
    from backend.services import checkin_next_week as c, week_draft as wd, v3_load_plan as v3
    monkeypatch.setattr(c, "next_week_start", lambda row: __import__("datetime").date(2026, 1, 5))
    monkeypatch.setattr(v3, "merge_v3_settings", lambda s: {"hours_available": 4})
    monkeypatch.setattr(v3, "settings_from_row", lambda r: {})
    monkeypatch.setattr(wd, "preview_week", lambda *a, **k: {"sessions": [
        {"session_type": "easy", "minutes": 142}], "signals": {}, "target_tss": 300, "planned_tss": 280, "draft_notes": []})
    db = SimpleNamespace(get=lambda *a: None)
    out = c.build_preview(db, None, SimpleNamespace(), {"hours": 3})
    blob = str(out)
    assert "Hours 3 h 00" in blob and "Plan settings has 4 h 00" in blob and "2 h 22" in blob
    assert "2.37" not in blob
