"""#2224: scripts/smoke_prd.py logic, in-process (no live HTTP)."""
import json

from scripts import smoke_prd


class _R:
    def __init__(self, code, body):
        self.status_code, self._b = code, body

    def json(self):
        return self._b


class FakeClient:
    def __init__(self, ctl_season=50):
        self.deleted = []
        self.ctl_season = ctl_season

    def get(self, path, params=None):
        if path.endswith("/status") and "/api/strava" in path or path == "/api/stryd/status":
            return _R(200, {"connected": True})
        if path == "/api/home/revamp":
            return _R(200, {"trends": {"range": {"fitness": {"current": {"ctl": 50, "atl": 20}}}}})
        if path == "/api/training-load/current":
            return _R(200, {"ctl": self.ctl_season, "atl": 20})
        if path == "/api/workouts":
            return _R(200, [{"id": "w"}])
        if path == "/api/planned-sessions":
            return _R(200, {"days": [{"planned": [{"id": "p1", "status": "draft"}]}]})
        if path == "/api/planned-sessions/p1/drawer":
            return _R(200, {})
        if path == "/api/races":
            return _R(200, [{"id": "r"}])
        return _R(200, {})

    cookies = {"csrf-token": "t"}

    def post(self, path, json=None, headers=None):
        return _R(201, {"id": "e1"})

    def delete(self, path, headers=None):
        self.deleted.append(path)
        return _R(204, None)


def test_smoke_all_green_and_write_reverted():
    c = FakeClient()
    res = smoke_prd.run_smoke(c)
    assert all(r["ok"] for r in res), json.dumps(res)
    assert c.deleted == ["/api/weight-entries/e1"]


def test_smoke_flags_cross_screen_mismatch():
    res = smoke_prd.run_smoke(FakeClient(ctl_season=51))
    bad = [r["name"] for r in res if not r["ok"]]
    assert bad == ["numbers:ctl"]


def test_smoke_flags_over_budget():
    res = smoke_prd.run_smoke(FakeClient(), budget_s=-1)
    assert any(r["name"] == "home" and not r["ok"] for r in res)
