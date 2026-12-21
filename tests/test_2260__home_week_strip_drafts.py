"""#2260: Home strip shows planned + draft sessions, totals = applied target, refresh event wired."""
from datetime import date
from pathlib import Path

from backend.services import home_cache
from backend.services.home_kpi_lines import week_strip_payload

ROOT = Path(__file__).resolve().parents[1]


def _board():
    days = [{"date": f"2026-12-{21 + i}", "items": [], "recovery": None} for i in range(7)]
    days[3]["items"] = [{"id": "p1", "kind": "run", "name": "Easy", "status": "planned", "estimated_tss": 30, "tss": 30}]
    days[3]["recovery"] = {"day": 1, "of": 4}
    drafts = [{"id": "d1", "date": "2026-12-24", "kind": "run", "name": "Easy 35 min", "status": "draft", "estimated_tss": 28, "tss": 28},
              {"id": "d2", "date": "2026-12-25", "kind": "run", "name": "Long", "status": "draft", "estimated_tss": 60, "tss": 60}]
    return {"week_start": "2026-12-21", "days": days, "drafts": drafts, "totals": {"done_tss": 0, "target_tss": 999}, "view": {}}


def test_strip_includes_planned_and_drafts():
    w = week_strip_payload(_board(), date(2026, 12, 21), 269)
    thu = next(d for d in w["days"] if d["date"] == "2026-12-24")
    assert [s["state"] for s in thu["sessions"]] == ["planned", "draft"] or {s["state"] for s in thu["sessions"]} == {"planned", "draft"}
    assert any(s["draft"] for s in thu["sessions"])
    fri = next(d for d in w["days"] if d["date"] == "2026-12-25")
    assert fri["sessions"][0]["draft"] is True


def test_strip_totals_use_applied_target_and_recovery_tag():
    w = week_strip_payload(_board(), date(2026, 12, 21), 269)
    assert w["target_tss"] == 269
    assert next(d for d in w["days"] if d["date"] == "2026-12-24")["recovery"] == {"day": 1, "of": 4}


def test_every_plan_write_path_invalidates_home_cache():
    for path in ("/api/week-draft/fill", "/api/planned-sessions/x/skip", "/api/planned-sessions/bulk",
                 "/api/plan/revamp-warnings/apply", "/api/races/1", "/api/load-plan/x", "/api/plan-settings"):
        for m in ("POST", "PATCH", "DELETE"):
            assert home_cache.should_invalidate(m, path), (m, path)


def test_client_event_wired():
    ev = (ROOT / "frontend/js/lib/week-changed.js").read_text()
    assert '"week-changed"' in ev and "planned-sessions" in ev and "week-draft" in ev
    assert "week-changed" in (ROOT / "frontend/js/home-v4.js").read_text()
    for page in ("v2-home", "v2-training-plan"):
        assert "week-changed.js" in (ROOT / f"frontend/pages/{page}.html").read_text()
