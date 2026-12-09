"""#2067 — UAT-only POST /auth/test-login (in-process, no live HTTP)."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import auth
from backend.routers import test_login as tl

TOKEN = "s3cret-uat-token"
ATHLETE = {"id": "00000000-0000-0000-0000-000000002067", "name": tl.TEST_ATHLETE_NAME, "is_admin": False}


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    tl._failures.clear()
    monkeypatch.setenv("LOOKOUT_UAT_TOKEN", TOKEN)
    monkeypatch.setattr(tl, "_find_test_athlete", lambda: dict(ATHLETE))
    yield
    tl._failures.clear()


def _app(monkeypatch, env):
    if env is None:
        monkeypatch.delenv("APP_ENV", raising=False)
    else:
        monkeypatch.setenv("APP_ENV", env)
    app = FastAPI()
    tl.include_if_uat(app)
    return app


def test_right_token_sets_session_for_test_athlete(monkeypatch):
    c = TestClient(_app(monkeypatch, "uat"))
    r = c.post("/auth/test-login", headers={"Authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 200
    assert r.json()["name"] == tl.TEST_ATHLETE_NAME
    cookie = r.cookies.get("session")
    assert cookie
    assert auth.read_session_cookie(cookie)["user_id"] == ATHLETE["id"]


def test_wrong_or_missing_token_401(monkeypatch):
    c = TestClient(_app(monkeypatch, "uat"))
    assert c.post("/auth/test-login", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert c.post("/auth/test-login").status_code == 401
    assert "session" not in c.cookies


def test_unset_server_token_never_authenticates(monkeypatch):
    monkeypatch.delenv("LOOKOUT_UAT_TOKEN")
    c = TestClient(_app(monkeypatch, "uat"))
    assert c.post("/auth/test-login", headers={"Authorization": "Bearer "}).status_code == 401
    assert c.post("/auth/test-login", headers={"Authorization": "Bearer x"}).status_code == 401


def test_failures_are_rate_limited(monkeypatch):
    c = TestClient(_app(monkeypatch, "uat"))
    for _ in range(tl._MAX_FAILURES):
        assert c.post("/auth/test-login", headers={"Authorization": "Bearer bad"}).status_code == 401
    r = c.post("/auth/test-login", headers={"Authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 429


def test_missing_token_attempt_is_logged(monkeypatch, caplog):
    c = TestClient(_app(monkeypatch, "uat"))
    with caplog.at_level("WARNING"):
        c.post("/auth/test-login")
    assert any("without token" in m for m in caplog.messages)


def test_unseeded_athlete_503(monkeypatch):
    monkeypatch.setattr(tl, "_find_test_athlete", lambda: None)
    c = TestClient(_app(monkeypatch, "uat"))
    r = c.post("/auth/test-login", headers={"Authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 503


@pytest.mark.parametrize("env", [None, "", "prd", "production", "local", "test"])
def test_other_envs_404_and_absent_from_openapi(monkeypatch, env):
    app = _app(monkeypatch, env)
    c = TestClient(app)
    r = c.post("/auth/test-login", headers={"Authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 404
    assert "/auth/test-login" not in app.openapi()["paths"]


def test_production_settings_never_register_on_real_app(monkeypatch):
    """The real app (no APP_ENV=uat at import) must not expose the route."""
    monkeypatch.setenv("APP_ENV", "prd")
    import backend.main as m

    assert tl.include_if_uat(FastAPI()) is False
    assert "/auth/test-login" not in {getattr(r, "path", None) for r in m.app.routes}
    assert "/auth/test-login" not in m.app.openapi()["paths"]
    r = TestClient(m.app).post("/auth/test-login", headers={"Authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 404
