"""#2400 — re-enabling the setting needs no new connection; saved data and code stay."""
from unittest.mock import MagicMock, patch

from backend.services import drive_sleep_sync as dss


def test_paused_run_does_not_touch_stored_connection_or_data(monkeypatch):
    monkeypatch.delenv("DRIVE_SLEEP_SYNC_ENABLED", raising=False)
    session = MagicMock()
    with patch.object(dss, "_get_session", return_value=session):
        dss.run_scheduled_sleep_sync()
        dss.sync_drive_sleep_for_user("u")
    session.__enter__.assert_not_called()
    session.query.assert_not_called()
    session.delete.assert_not_called()


def test_resume_uses_saved_credentials(monkeypatch):
    calls = []
    monkeypatch.setenv("DRIVE_SLEEP_SYNC_ENABLED", "1")
    with patch.object(dss, "_get_all_google_credential_user_ids", return_value=["saved-user"]), \
         patch.object(dss, "sync_drive_sleep_for_user", side_effect=lambda u: calls.append(u) or
                      {"files_seen": 0, "rows_imported": 0, "rows_updated": 0, "rows_skipped": 0}):
        dss.run_scheduled_sleep_sync()
    assert calls == ["saved-user"]
