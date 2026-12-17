"""#2213 — required-env registry, /api/health/config, env_parity."""
import importlib.util
import logging
import pathlib

from fastapi.testclient import TestClient

from backend import config_required as cr

ROOT = pathlib.Path(__file__).resolve().parent.parent
FULL = {
    "STRAVA_CLIENT_ID": "a", "STRAVA_CLIENT_SECRET": "b", "STRAVA_STATE_SECRET": "c",
    "STRYD_FERNET_KEY": "k", "DATABASE_URL": "x", "SESSION_SECRET": "s",
}


def test_missing_strava_var_is_named():
    env = dict(FULL); del env["STRAVA_CLIENT_SECRET"]
    assert cr.missing_for("strava", env) == ["STRAVA_CLIENT_SECRET"]
    assert cr.config_report(env)["strava"]["status"] == "missing"
    assert cr.config_report(FULL)["strava"]["status"] == "ok"


def test_startup_check_logs_only_for_connected(caplog):
    caplog.set_level(logging.ERROR)
    log = logging.getLogger("t")
    assert cr.log_startup_check(log, lambda k: False, {}) == {}
    res = cr.log_startup_check(log, lambda k: k == "strava", {})
    assert list(res) == ["strava"]
    assert "STRAVA_CLIENT_ID" in caplog.text


def test_health_config_names_only(monkeypatch):
    from backend.main import app
    monkeypatch.setenv("STRAVA_CLIENT_ID", "SECRETVALUE123")
    monkeypatch.delenv("STRAVA_STATE_SECRET", raising=False)
    r = TestClient(app).get("/api/health/config")
    assert r.status_code == 200
    body = r.json()
    assert body["providers"]["strava"] == {"status": "missing", "missing": ["STRAVA_STATE_SECRET"], "optional": False}
    assert "SECRETVALUE123" not in r.text


def test_env_doc_is_generated_from_registry():
    doc = (ROOT / "docs/release/env.md").read_text()
    assert doc == cr.render_env_doc()


def _parity():
    spec = importlib.util.spec_from_file_location("env_parity", ROOT / "scripts/env_parity.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def test_env_parity_names_only(tmp_path):
    m = _parity()
    a = m.names_from_env_text("A=1\nB=secret\n# C=3\nD=\n")
    b = m.names_from_env_text("A=1\nE=zzz\n")
    assert a == {"A", "B"}
    assert m.compare(a, b) == {"missing_in_second": ["B"], "extra_in_second": ["E"]}


def test_google_drive_required_only_when_sleep_sync_enabled():
    from backend.config_required import missing_for

    assert missing_for("google_drive", {}) == []
    assert missing_for("google_drive", {"DRIVE_SLEEP_SYNC_ENABLED": "0"}) == []
    assert "OAUTH_FERNET_KEY" in missing_for("google_drive", {"DRIVE_SLEEP_SYNC_ENABLED": "1"})
