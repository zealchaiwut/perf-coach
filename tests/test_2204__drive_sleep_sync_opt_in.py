from unittest.mock import patch

import backend.main as m
from backend.services import drive_sleep_sync as dss


def test_flag_unset_thread_not_started(monkeypatch):
    monkeypatch.delenv("DRIVE_SLEEP_SYNC_ENABLED", raising=False)
    with patch.object(m._threading, "Thread") as T, patch.object(dss, "run_scheduled_sleep_sync") as run:
        assert m._start_sleep_sync_thread() is None
        T.assert_not_called()
        run.assert_not_called()


def test_flag_zero_thread_not_started(monkeypatch):
    monkeypatch.setenv("DRIVE_SLEEP_SYNC_ENABLED", "0")
    with patch.object(m._threading, "Thread") as T:
        assert m._start_sleep_sync_thread() is None
        T.assert_not_called()


def test_flag_one_thread_started(monkeypatch):
    monkeypatch.setenv("DRIVE_SLEEP_SYNC_ENABLED", "1")
    with patch.object(m._threading, "Thread") as T:
        t = m._start_sleep_sync_thread()
        T.assert_called_once()
        assert T.call_args.kwargs["target"] is m._sleep_sync_scheduler_loop
        t.start.assert_called_once()
