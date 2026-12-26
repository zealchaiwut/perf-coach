"""#2400 — the Drive sleep import is paused by one setting (DRIVE_SLEEP_SYNC_ENABLED, off by default).

No live HTTP: Google/Drive calls are mocked and asserted not to run.
"""
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import backend.main as m
from backend.auth import resolve_user
from backend.services import drive_sleep_sync as dss


@pytest.fixture
def client():
    user = SimpleNamespace(id="00000000-0000-0000-0000-000000002400", is_admin=False)
    m.app.dependency_overrides[resolve_user] = lambda: user
    yield TestClient(m.app)
    m.app.dependency_overrides.pop(resolve_user, None)


@pytest.fixture
def off(monkeypatch):
    monkeypatch.delenv("DRIVE_SLEEP_SYNC_ENABLED", raising=False)


def test_setting_is_off_by_default(off):
    assert dss.sleep_import_enabled() is False


def test_scheduled_run_reads_nothing_from_google_when_off(off):
    with patch.object(dss, "_get_all_google_credential_user_ids") as ids, \
         patch.object(dss, "list_drive_sleep_files") as lst, \
         patch.object(dss, "refresh_token_if_needed") as refresh, \
         patch.object(dss._requests, "get") as http:
        dss.run_scheduled_sleep_sync()
    ids.assert_not_called()
    lst.assert_not_called()
    refresh.assert_not_called()
    http.assert_not_called()


def test_per_user_sync_and_backfill_do_nothing_when_off(off):
    with patch.object(dss, "_get_session") as sess, patch.object(dss._requests, "get") as http:
        r1 = dss.sync_drive_sleep_for_user("u")
        r2 = dss.backfill_drive_sleep_for_user("u")
    sess.assert_not_called()
    http.assert_not_called()
    assert r1["rows_imported"] == 0 and r1["paused"] is True
    assert r2["files_seen"] == 0 and r2["paused"] is True


def test_sync_endpoint_answers_paused_message(client, off):
    with patch.object(dss, "sync_drive_sleep_for_user") as sync:
        r = client.post("/api/integrations/drive-sleep/sync")
    assert r.status_code == 409
    assert r.json()["paused"] is True
    assert "paused" in r.json()["detail"].lower()
    sync.assert_not_called()


def test_connect_endpoint_answers_paused_message(client, off):
    r = client.get("/api/drive-sleep/connect")
    assert r.status_code == 409
    assert r.json()["paused"] is True


def test_callback_endpoint_answers_paused_message(client, off):
    r = client.get("/api/drive-sleep/callback?state=x&code=y")
    assert r.status_code == 409
    assert r.json()["paused"] is True


def test_no_first_import_after_google_connect_when_off(off):
    """The first backfill thread is only started when the setting is on."""
    src = open(m.__file__).read()
    i = src.index("if is_first_connect:")
    block = src[i:i + 300]
    assert "sleep_import_enabled()" in block
    assert block.index("sleep_import_enabled()") < block.index("_trigger_drive_sleep_backfill_background")


def test_turning_setting_on_again_needs_no_new_connection(monkeypatch):
    """Re-enable: the same stored credentials are used, the pipeline runs again."""
    monkeypatch.delenv("DRIVE_SLEEP_SYNC_ENABLED", raising=False)
    with patch.object(dss, "_get_all_google_credential_user_ids", return_value=["u1"]) as ids, \
         patch.object(dss, "sync_drive_sleep_for_user") as one:
        dss.run_scheduled_sleep_sync()
        ids.assert_not_called()
        monkeypatch.setenv("DRIVE_SLEEP_SYNC_ENABLED", "1")
        one.return_value = {"files_seen": 0, "rows_imported": 0, "rows_updated": 0, "rows_skipped": 0}
        dss.run_scheduled_sleep_sync()
    ids.assert_called_once()
    one.assert_called_once_with("u1")


def test_status_and_disconnect_endpoints_still_exist():
    paths = {r.path for r in m.app.routes}
    assert "/api/drive-sleep/status" in paths
    assert "/api/drive-sleep/disconnect" in paths or any("disconnect" in p and "drive-sleep" in p for p in paths)
    assert hasattr(dss, "upsert_sleep_records") and hasattr(dss, "merge_sleep_records_into_daily_metrics")
