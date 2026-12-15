"""#2202: strip/number card show 0 / target TSS in a race week with nothing done. In-process."""
from datetime import date
from backend.services.home_kpi_lines import week_strip_payload, kpi_lines


def race_week_board():
    days = [{"date": date(2026, 12, 14 + k).isoformat(), "items": []} for k in range(7)]
    # real week_payload shape: totals live under board["view"], none at top level
    return {"week_start": "2026-12-14", "days": days,
            "view": {"race_planned_tss": 153,
                     "totals": {"done_tss": 0, "planned_tss": 40, "target_tss": None, "km": 0.0}}}


def test_strip_reads_view_totals_and_week_board_target():
    w = week_strip_payload(race_week_board(), date(2026, 12, 15), 110)
    assert w["done_tss"] == 0 and w["target_tss"] == 110 and w["race_apart"] == 153 and w["pct"] == 0


def test_done_defaults_to_zero():
    b = race_week_board()
    b["view"]["totals"]["done_tss"] = None
    assert week_strip_payload(b, date(2026, 12, 15), 110)["done_tss"] == 0


def test_number_card_matches_strip():
    tot = {"done_tss": 0, "target_tss": 110, "km": 0.0}
    k = {"week": {"totals": tot, "race_planned_tss": 153}}
    L = kpi_lines(k)["week"]
    assert L["of"] == 110 and L["pct"] == 0 and "race 153 apart" in L["sub"]
