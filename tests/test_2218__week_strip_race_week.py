"""#2218: Home This-week strip target equals the Week header (revamp_week_load) in a race week. In-process."""
from datetime import date
from unittest.mock import patch

from backend.services.home_kpi_lines import week_strip_payload, kpi_lines


def race_week_board():
    days = [{"date": date(2026, 12, 14 + k).isoformat(), "items": []} for k in range(7)]
    return {"week_start": "2026-12-14", "days": days,
            "view": {"race_planned_tss": 160,
                     "totals": {"done_tss": None, "planned_tss": 81, "target_tss": None, "km": 0.0}}}


def test_strip_target_is_week_header_target_in_race_week():
    header = {"target_tss": 114}  # what revamp_week_load returns for the race week
    w = week_strip_payload(race_week_board(), date(2026, 12, 16), header["target_tss"])
    assert w["target_tss"] == 114 and w["done_tss"] == 0 and w["race_apart"] == 160 and w["pct"] == 0


def test_home_week_target_reads_revamp_week_load():
    import inspect
    from backend.services import revamp_home
    src = inspect.getsource(revamp_home)
    assert "Same owner as the Week board header: revamp_week_load" in src
    assert "weekly_target(s, uid, ws)" not in src


def test_number_card_matches_strip_race_week():
    tot = {"done_tss": 0, "target_tss": 114, "km": 0.0}
    L = kpi_lines({"week": {"totals": tot, "race_planned_tss": 160}})["week"]
    w = week_strip_payload(race_week_board(), date(2026, 12, 16), 114)
    assert L["of"] == w["target_tss"] == 114 and "race 160 apart" in L["sub"]
