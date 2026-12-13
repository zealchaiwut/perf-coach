"""Phase B — bundle merges (week-bundle, home summary v2, Perf boot)."""
from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MAIN = (REPO / "backend" / "main.py").read_text(encoding="utf-8")
PLAN_JS = (REPO / "frontend" / "js" / "training-plan.js").read_text(encoding="utf-8")
HOME_JS = ""  # #2155: legacy Home file removed
HOME_RTS = ""  # #2155: legacy Home file removed
HOME_RACE = ""  # #2155: legacy Home file removed
PERF_JS = (REPO / "frontend" / "js" / "training-performance.js").read_text(encoding="utf-8")


def test_week_bundle_route_exists():
    assert 'def get_plan_week_bundle' in MAIN
    assert '"/api/plan/week-bundle"' in MAIN or "'/api/plan/week-bundle'" in MAIN
    assert "include_load_plan" in MAIN


def test_plan_fe_uses_week_bundle():
    assert "/api/plan/week-bundle" in PLAN_JS
    assert "function _applyWeekBundle" in PLAN_JS
    # init should not separately call load-plan anymore
    init = PLAN_JS[PLAN_JS.find("init: function ()") : PLAN_JS.find("init: function ()") + 900]
    assert "_loadLoadPlan()" not in init










def test_perf_bundle_carries_boot_fields():
    assert '"performance": perf' in MAIN
    assert '"prs": prs' in MAIN
    assert '"workout_meta": workout_meta' in MAIN
    assert '"timezone"' in MAIN


def test_perf_fe_applies_bundle_boot_fields():
    assert "_applyPerfScoresFromBundle" in PERF_JS
    assert "bundle.workout_meta" in PERF_JS
    assert "bundle.performance" in PERF_JS
    # _perfBoot must not fan out prefs/scores/feeds/prs itself
    boot = PERF_JS[PERF_JS.find("function _perfBoot") : PERF_JS.find("function _perfBoot") + 700]
    assert "/api/user-preferences" not in boot
    assert "_loadPerfScores" not in boot
