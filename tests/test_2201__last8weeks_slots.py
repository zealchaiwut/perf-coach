"""#2201 — Last 8 weeks: shared slots, avg lines, month labels, stubs."""
from __future__ import annotations

import uuid
from datetime import date
from types import SimpleNamespace

from backend.services.home_kpi_lines import trend_card
from backend.services.long_run_ladder import last_weeks_slots

TODAY = date(2026, 12, 15)
STARTS = ["2026-10-26", "2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23", "2026-11-30", "2026-12-07", "2026-12-14"]


def run(d, km, secs):
    return SimpleNamespace(id=uuid.uuid4(), workout_date=d, distance_km=km, duration_seconds=secs,
                           start_time=None, workout_type="run")


def test_ladder_padded_to_same_8_week_starts():
    r = last_weeks_slots([run(date(2026, 11, 29), 20, 7200)], [], TODAY)
    assert [s["week_start"] for s in r["slots"]] == STARTS
    assert r["slots"][4]["actual_seconds"] == 7200
    assert r["slots"][0]["actual_seconds"] is None and r["slots"][0]["distance_km"] is None
    assert r["slots"][7]["is_current_week"]


def test_ladder_avg_excludes_current_week():
    r = last_weeks_slots([run(date(2026, 11, 29), 20, 7200), run(date(2026, 12, 8), 10, 3600), run(date(2026, 12, 15), 30, 20000)], [], TODAY)
    assert r["avg_seconds"] == 5400 and r["avg_label"] == "1:30"


def _wl():
    weeks = [{"week_start": s, "tss_total": 100.0 * (i % 3), "distance_km": 10.0, "is_current_week": s == STARTS[-1]} for i, s in enumerate(STARTS)]
    weeks[-1]["tss_total"] = 0
    return {"weeks": weeks, "block_average": {"tss_total": 267, "distance_km": 30}}


def test_trend_card_aligned_slots_months_stubs_avg():
    ladder = {"last8": last_weeks_slots([run(date(2026, 11, 29), 20, 7200)], [], TODAY)}
    c = trend_card(_wl(), ladder, {})
    assert [b["week_start"] for b in c["bars"]] == [b["week_start"] for b in c["ladder"]] == STARTS
    assert len(c["bars"]) == len(c["ladder"]) == 8
    assert [b["month"] for b in c["bars"]] == ["Oct", "Nov", None, None, None, None, "Dec", None]
    assert c["bars"][-1]["cur"] and not c["bars"][-1]["empty"] and c["ladder"][-1]["cur"]
    assert c["ladder"][0]["empty"] and not c["ladder"][4]["empty"]
    assert c["avg_tss"] == 267 and c["avg_ladder_label"] == "avg 2:00"
    assert "TSS" in c["bars"][1]["title"] and c["bars"][1]["title"].startswith("week of 2 Nov")
    assert "20.0 km" in c["ladder"][4]["title"] and "29 Nov" in c["ladder"][4]["title"]


def test_trend_card_without_ladder_still_has_8_slots():
    c = trend_card(_wl(), {"available": False}, {})
    assert len(c["ladder"]) == 8 and all(b["empty"] or b["cur"] for b in c["ladder"])
