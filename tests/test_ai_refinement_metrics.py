"""#2289 U-5: refinement metrics, kill switch and admin route. In-process, no live HTTP."""
from backend.services import ai_refinement_metrics as m
from backend.services import refine_week_draft as rw


def test_accept_rate_per_kind_counts_only_valid():
    items = [
        {"kind": "pick", "valid": True, "decision": "accepted"},
        {"kind": "pick", "valid": True, "decision": "kept_python"},
        {"kind": "pick", "valid": False, "decision": "pending"},
        {"kind": "day_swap", "valid": True, "decision": "accepted"},
    ]
    r = m.accept_rate_by_kind(items)
    assert r["pick"] == {"proposed": 3, "valid": 2, "accepted": 1, "accept_rate": 0.5}
    assert r["day_swap"]["accept_rate"] == 1.0
    assert m.accept_rate_by_kind([]) == {}


def test_kept_unchanged_share():
    s = [{"status": "done_auto", "edited_after": False},
         {"status": "done_manual", "edited_after": True},
         {"status": "missed", "edited_after": False},
         {"status": "planned", "edited_after": False}]  # not finished: ignored
    assert m.kept_unchanged_share(s) == {"finished": 3, "kept_unchanged": 1, "share": 0.333}
    assert m.kept_unchanged_share([])["share"] is None


def test_outcome_summary_execution_and_rpe_vs_plan():
    s = [{"execution_pct": 80, "rpe": 7, "planned_rpe": 6},
         {"execution_pct": 100, "rpe": 5, "planned_rpe": 6},
         {"execution_pct": None, "rpe": None, "planned_rpe": 6}]
    o = m.outcome_summary(s)
    assert o == {"n": 3, "avg_execution_pct": 90.0, "avg_rpe_vs_plan": 0.0}


def test_kill_switch_parsing(monkeypatch):
    import backend.services.app_config as ac
    for val, want in (("1", True), ("0", False), ("false", False), ("OFF", False), ("", True)):
        monkeypatch.setattr(ac, "get_app_config", lambda k, d="": val)
        assert m.refinement_globally_enabled() is want


def test_kill_switch_disables_refinement(monkeypatch):
    monkeypatch.setattr(rw.llm, "llm_enabled", lambda: True)
    monkeypatch.setattr(m, "refinement_globally_enabled", lambda: False)
    assert rw._enabled({"ai_refine_enabled": True}) is False
    monkeypatch.setattr(m, "refinement_globally_enabled", lambda: True)
    assert rw._enabled({"ai_refine_enabled": True}) is True


def test_admin_routes_registered_and_gated():
    from fastapi.testclient import TestClient
    from backend.main import app
    paths = {getattr(r, "path", "") for r in app.routes}
    assert {"/admin/ai-refinement", "/api/admin/ai-refinement",
            "/api/admin/ai-refinement/kill-switch"} <= paths
    c = TestClient(app)
    assert c.get("/admin/ai-refinement").status_code in (200, 403)
