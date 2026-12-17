"""#2241 manifest shortcuts, opt-in push after sync. In-process only, no live HTTP."""
import json
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient

from backend import main as m
from backend.routers import mobile
from backend.services import web_push
from backend.config_required import config_report

REPO = Path(__file__).resolve().parents[1]
KEYS = {"VAPID_PUBLIC_KEY": "pub", "VAPID_PRIVATE_KEY": "priv", "VAPID_SUBJECT": "mailto:a@b.c"}


class _U:
    id = uuid.uuid4()


@pytest.fixture()
def client():
    m.app.dependency_overrides[mobile.resolve_user] = lambda: _U()
    try:
        yield TestClient(m.app)
    finally:
        m.app.dependency_overrides.pop(mobile.resolve_user, None)


# AC: long-press shortcuts open the right screens
def test_manifest_served_with_four_shortcuts_and_icons():
    r = TestClient(m.app).get("/manifest.webmanifest")
    assert r.status_code == 200
    sc = r.json()["shortcuts"]
    assert [s["url"] for s in sc] == ["/m/gym/start", "/m/log/review", "/m/more/checkin", "/m/race"]
    assert [s["name"] for s in sc] == ["Start gym session", "Review last run", "Check in", "Race plan"]
    for s in sc:
        assert s["icons"], s
        for ic in s["icons"]:
            assert (REPO / "frontend" / ic["src"].lstrip("/")).is_file()
    # Every shortcut url sits inside the manifest scope and under the phone shell.
    scope = r.json()["scope"]
    assert all(s["url"].startswith("/m/") and s["url"].startswith(scope) for s in sc)


def test_shortcut_urls_are_served_by_the_phone_shell():
    c = TestClient(m.app, follow_redirects=False)
    base = c.get("/m/week").status_code
    for u in ("/m/gym/start", "/m/log/review", "/m/more/checkin", "/m/race"):
        assert c.get(u).status_code == base


# AC: push stays off, nothing errors, without keys
def test_no_keys_means_push_off_and_nothing_sent():
    assert web_push.push_enabled({}) is False
    sender = MagicMock()
    with patch.object(web_push, "run_ids_snapshot", return_value={"new"}):
        assert web_push.notify_new_runs(MagicMock(), _U.id, set(), sender=sender, env={}) == 0
    sender.assert_not_called()


def test_vapid_vars_are_optional_in_config_report():
    rep = config_report({})
    assert rep["web_push"]["optional"] is True


# AC: push arrives after a sync that brings a new run
def test_new_run_after_sync_sends_fixed_text_once_per_subscription():
    subs = [SimpleNamespace(endpoint="e1", p256dh="k", auth="a"), SimpleNamespace(endpoint="e2", p256dh="k", auth="a")]
    db = MagicMock()
    db.query.return_value.filter.return_value.all.return_value = subs
    sender = MagicMock()
    with patch.object(web_push, "run_ids_snapshot", return_value={"r1", "r2"}):
        n = web_push.notify_new_runs(db, _U.id, {"r1"}, sender=sender, env=KEYS)
    assert n == 2 and sender.call_count == 2
    payload = json.loads(sender.call_args[0][1])
    assert payload == {"title": "New run synced", "body": "Review it (20 s)", "url": "/m/log/review"}


def test_sync_with_no_new_run_sends_nothing():
    sender = MagicMock()
    with patch.object(web_push, "run_ids_snapshot", return_value={"r1"}):
        assert web_push.notify_new_runs(MagicMock(), _U.id, {"r1"}, sender=sender, env=KEYS) == 0
    sender.assert_not_called()


def test_failed_send_never_raises_and_gone_subscription_is_dropped():
    gone = SimpleNamespace(endpoint="e", p256dh="k", auth="a")
    db = MagicMock()
    db.query.return_value.filter.return_value.all.return_value = [gone]

    class Gone(Exception):
        response = SimpleNamespace(status_code=410)

    def boom(*a):
        raise Gone()

    assert web_push.send_to_user(db, _U.id, {"title": "x"}, sender=boom, env=KEYS) == 0
    db.delete.assert_called_once_with(gone)


# AC: no push prompt unasked — the server only offers the toggle; subscribing is explicit
def test_config_route_hides_toggle_without_keys(client, monkeypatch):
    for k in KEYS:
        monkeypatch.delenv(k, raising=False)
    j = client.get("/api/mobile/push/config").json()
    assert j == {"enabled": False, "public_key": None}


def test_config_route_returns_public_key_only(client, monkeypatch):
    for k, v in KEYS.items():
        monkeypatch.setenv(k, v)
    j = client.get("/api/mobile/push/config").json()
    assert j == {"enabled": True, "public_key": "pub"}


def test_subscribe_conflicts_when_push_not_configured(client, monkeypatch):
    for k in KEYS:
        monkeypatch.delenv(k, raising=False)
    r = client.post("/api/mobile/push/subscribe", json={"endpoint": "https://x", "keys": {"p256dh": "a", "auth": "b"}})
    assert r.status_code == 409


def test_subscribe_rejects_incomplete_subscription(client, monkeypatch):
    for k, v in KEYS.items():
        monkeypatch.setenv(k, v)
    with patch.object(mobile, "Session") as S:
        S.return_value.__enter__.return_value = MagicMock()
        r = client.post("/api/mobile/push/subscribe", json={"endpoint": "https://x", "keys": {}})
    assert r.status_code == 422


def test_sync_pass_never_fails_the_sync(monkeypatch):
    from backend.services import sync_runner
    for k, v in KEYS.items():
        monkeypatch.setenv(k, v)
    with patch.object(web_push, "notify_new_runs", side_effect=RuntimeError("db down")), \
            patch.object(sync_runner, "Session"):
        sync_runner.run_push_notifier(_U.id, set())  # must not raise
