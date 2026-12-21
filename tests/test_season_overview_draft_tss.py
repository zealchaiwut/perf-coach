"""#2279 current_week days carry draft_tss; a draft-only day is the new "draft" state."""
from datetime import date

from backend.services.season_overview import current_week_from_view

TODAY = date(2027, 1, 20)


def _view():
    days = [{"date": date(2027, 1, 18 + i).isoformat(), "items": []} for i in range(7)]
    return {"week_start": "2027-01-18", "days": days, "totals": {"target_tss": 329}, "phase": "build"}


def test_draft_tss_per_day_and_state():
    cw = current_week_from_view(_view(), TODAY, {"2027-01-22": 55, "2027-01-23": 40})
    by = {d["date"]: d for d in cw["days"]}
    assert by["2027-01-22"]["draft_tss"] == 55 and by["2027-01-22"]["state"] == "draft"
    assert by["2027-01-21"]["draft_tss"] == 0 and by["2027-01-21"]["state"] == "empty"
    assert cw["draft_tss"] == 95


def test_no_drafts_leaves_states_unchanged():
    cw = current_week_from_view(_view(), TODAY)
    assert all(d["draft_tss"] == 0 and d["state"] == "empty" for d in cw["days"])


def test_past_draft_day_is_not_draft_state():
    cw = current_week_from_view(_view(), TODAY, {"2027-01-18": 30})
    assert cw["days"][0]["state"] == "empty"
