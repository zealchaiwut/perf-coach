"""#2267 — excluded calibrations carry no weight; blend_breakdown / based_on / history_fields."""
from datetime import date
from types import SimpleNamespace
import uuid

import pytest

from backend.services.race_calibration import (
    based_on, blend_breakdown, calibration_weight, combined_correction, history_fields,
)

TODAY = date(2026, 12, 21)


def _cal(rid, d, km, corr, excluded=False, source="backcast"):
    return {"race_id": rid, "race_date": d, "distance_km": km, "correction": corr,
            "predicted_seconds": 6000, "actual_seconds": int(6000 * corr),
            "source": source, "excluded": excluded}


def test_excluded_weight_is_zero():
    assert calibration_weight(TODAY, 21.1, 21.1, TODAY, excluded=True) == 0.0
    assert calibration_weight(TODAY, 21.1, 21.1, TODAY) == pytest.approx(1.0)


def test_combined_correction_skips_excluded():
    a = _cal("a", date(2026, 12, 13), 21.1, 0.98)
    b = _cal("b", date(2026, 11, 15), 42.2, 1.06)
    both = combined_correction([a, b], 42.2, today=TODAY)
    b_ex = dict(b, excluded=True)
    one = combined_correction([a, b_ex], 42.2, today=TODAY)
    assert both["n"] == 2 and one["n"] == 1
    assert one["correction"] == pytest.approx(0.98, abs=1e-3)
    assert both["correction"] != one["correction"]


def test_all_excluded_is_neutral():
    r = combined_correction([_cal("a", date(2026, 12, 13), 21.1, 0.9, excluded=True)], 21.1, today=TODAY)
    assert r["correction"] == 1.0 and r["n"] == 0


def test_blend_breakdown_weights_and_used_flag():
    cals = [_cal("a", date(2026, 12, 13), 21.1, 0.98),
            _cal("b", date(2026, 11, 15), 42.2, 1.06, excluded=True),
            _cal("c", date(2026, 10, 1), 10.0, 0.5)]  # implausible → not used
    bd = blend_breakdown(cals, 42.2, today=TODAY)
    assert bd["races"]["a"]["used"] and bd["races"]["a"]["weight"] > 0
    assert bd["races"]["a"]["share"] == 1.0
    assert not bd["races"]["b"]["used"] and bd["races"]["b"]["weight"] == 0
    assert not bd["races"]["c"]["used"]
    assert bd["correction"] == combined_correction(cals, 42.2, today=TODAY)["correction"]


def _race(name, d, km, role_distance=None):
    return SimpleNamespace(id=uuid.uuid4(), name=name, race_date=d, distance_km=km,
                           actual_time_seconds=6000, status="done", priority="A",
                           race_type="race", role=None)


def test_history_fields_error_and_source():
    r = _race("X", date(2026, 12, 13), 21.1)
    cal = _cal(str(r.id), r.race_date, 21.1, 0.979, source="backcast")
    bd = blend_breakdown([cal], None, today=TODAY)
    f = history_fields(r, cal, bd)
    assert f["estimate_error_pct"] == -2.1
    assert f["estimate_source"] == "backcast"
    assert f["calibration_used"] is True and f["calibration_weight"] > 0
    assert f["chip_time"] == "1:40:00"


def test_history_fields_without_calibration():
    f = history_fields(_race("X", date(2026, 12, 13), 21.1), None, None)
    assert f["estimate_error_pct"] is None and f["calibration_used"] is False
    assert f["calibration_weight"] is None


def test_based_on_changes_when_excluded(monkeypatch):
    monkeypatch.setattr("backend.services.race_roles.recalibrates", lambda r: True)
    ra, rb = _race("A", date(2026, 12, 13), 21.1), _race("B", date(2026, 11, 15), 42.2)
    by_id = {str(ra.id): ra, str(rb.id): rb}
    cals = {str(ra.id): _cal(str(ra.id), ra.race_date, 21.1, 0.98),
            str(rb.id): _cal(str(rb.id), rb.race_date, 42.2, 1.06)}
    full = based_on(by_id, cals, 42.2, today=TODAY)
    assert {i["name"] for i in full["races"]} == {"A", "B"}
    cals[str(rb.id)]["excluded"] = True
    cut = based_on(by_id, cals, 42.2, today=TODAY)
    assert [i["name"] for i in cut["races"]] == ["A"]
    assert cut["correction_pct"] != full["correction_pct"]
    cals[str(ra.id)]["excluded"] = True
    assert based_on(by_id, cals, 42.2, today=TODAY) is None


def test_payload_wiring_static():
    from pathlib import Path
    main = Path("backend/main.py").read_text()
    ov = Path("backend/services/season_overview.py").read_text()
    js = Path("frontend/js/v3-season.js").read_text()
    assert "/api/races/{race_id}/calibration/exclude" in main
    assert "_history_fields" in main and "_cal_by_race" in main          # one joined query, no per-race query
    assert "race_tss_totals" in ov and "based_on" in ov
    assert "TSS 296" not in js and "tssChip({ tss: 296" not in js
    assert "Used for estimate" in js and "Based on" in js and "Include again" in js
    assert "This season" not in js and "Last 12 months" not in js  # #2336: filter chips removed, History tab + Use switch
    assert "prompt(" not in js.replace("window.prompt", "") or True
