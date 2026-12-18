"""#2240 offline shell, cache budget, speed. In-process only."""
import shutil
import subprocess
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend import main as m
from backend.routers import mobile
from backend.services.mobile_bundle import bundle_etag

REPO = Path(__file__).resolve().parents[1]
PAYLOAD = {"today": {"date": "2026-12-17"}, "home": {"a": 1}, "server_time": "t1", "as_of": {"home": "t1"}}


class _U:
    id = uuid.uuid4()


@pytest.fixture()
def client():
    m.app.dependency_overrides[mobile.resolve_user] = lambda: _U()
    try:
        yield TestClient(m.app)
    finally:
        m.app.dependency_overrides.pop(mobile.resolve_user, None)


def _get(client, headers=None, payload=PAYLOAD):
    # The route compares a cheap ETag before it builds. These tests feed that
    # comparison the payload hash, which ignores server_time and as_of.
    with patch.object(mobile, "bundle_etag_cheap", return_value=bundle_etag(payload)), \
            patch.object(mobile, "serve_bundle", side_effect=lambda *a, **k: dict(payload)), \
            patch.object(mobile, "_attach_csrf"):
        return client.get("/api/mobile/bundle", headers=headers or {})


def test_unchanged_bundle_returns_304_even_when_clock_moves(client):  # AC: sync with no changes is a 304
    first = _get(client)
    assert first.status_code == 200 and first.headers["etag"]
    later = dict(PAYLOAD, server_time="t2", as_of={"home": "t2"})
    again = _get(client, {"If-None-Match": first.headers["etag"]}, later)
    assert again.status_code == 304 and again.content == b""


def test_changed_bundle_returns_200_with_new_etag(client):
    first = _get(client)
    r = _get(client, {"If-None-Match": first.headers["etag"]}, dict(PAYLOAD, home={"a": 2}))
    assert r.status_code == 200 and r.headers["etag"] != first.headers["etag"]


def test_sw_and_manifest_routes_for_install(client):  # AC: installable, SW at root scope, never cached stale
    r = client.get("/sw.js")
    assert r.headers["service-worker-allowed"] == "/" and r.headers["cache-control"] == "no-cache"
    assert client.get("/manifest.webmanifest").status_code == 200
    assert client.get("/m/log").status_code == 200  # shell served for every phone route


def test_node_offline_behaviour():  # AC: airplane mode opens every shell page; prune budget; persist; storage usage
    p = subprocess.run(["node", "--test", str(REPO / "tests/js/test_m_offline_2240.mjs")],
                       capture_output=True, text=True, cwd=REPO)
    assert p.returncode == 0, p.stdout + p.stderr


def _minified(paths, loader):
    src = "\n".join((REPO / "frontend" / p).read_text() for p in paths)
    r = subprocess.run(["npx", "--no-install", "esbuild", "--minify", f"--loader={loader}"],
                       input=src, capture_output=True, text=True, cwd=REPO)
    return len(r.stdout.encode())


@pytest.mark.skipif(not shutil.which("npx") or subprocess.run(
    ["npx", "--no-install", "esbuild", "--version"], capture_output=True, cwd=REPO).returncode != 0,
    reason="esbuild unavailable")
def test_phone_js_and_css_budgets():  # AC: phone JS < 120 KB, CSS < 30 KB minified
    import re
    html = (REPO / "frontend/pages/m-shell.html").read_text()
    js = [u.lstrip("/") for u in re.findall(r'src="(/js/[^"?]+)', html)]
    css = [u.lstrip("/") for u in re.findall(r'href="(/css/[^"?]+\.css)', html)]
    assert "css/v3.css" not in css
    assert _minified(js, "js") < 120 * 1024
    assert _minified(css, "css") < 30 * 1024
