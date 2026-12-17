"""#2092: durable Home snapshot behind the 60 s in-process cache."""
import uuid
from unittest.mock import patch

from backend.services import home_cache

UID = uuid.uuid4()
DAY = "2026-12-10"
SIG = f"home|{DAY}"


def _row(payload, taken, sig=SIG):
    return (sig, {"snapshot_at": taken, "payload": payload})


def test_snapshot_read_returns_fresh_payload():
    with patch.object(home_cache, "_read_row", return_value=_row({"a": 1}, 1000.0)):
        assert home_cache.snapshot_read(UID, DAY, now=lambda: 1100.0) == {"a": 1}


def test_snapshot_read_rejects_stale_wrong_day_and_missing():
    with patch.object(home_cache, "_read_row", return_value=_row({"a": 1}, 1000.0)):
        assert home_cache.snapshot_read(UID, DAY, now=lambda: 1000.0 + home_cache.SNAPSHOT_MAX_AGE + 1) is None
        assert home_cache.snapshot_read(UID, "2026-12-11", now=lambda: 1001.0) is None
    with patch.object(home_cache, "_read_row", return_value=None):
        assert home_cache.snapshot_read(UID, DAY) is None
    with patch.object(home_cache, "_read_row", return_value=(SIG, {"junk": 1})):
        assert home_cache.snapshot_read(UID, DAY) is None


def test_snapshot_read_survives_db_error():
    with patch.object(home_cache, "_read_row", side_effect=RuntimeError("db down")):
        assert home_cache.snapshot_read(UID, DAY) is None


def test_cold_process_serves_snapshot_without_computing():
    home_cache.invalidate()
    calls = []
    with patch.object(home_cache, "snapshot_read", return_value={"from": "snapshot"}), \
         patch.object(home_cache, "snapshot_write") as w:
        out = home_cache.get_or_snapshot(UID, DAY, lambda: calls.append(1) or {"from": "live"})
    assert out == {"from": "snapshot"} and not calls
    w.assert_not_called()
    home_cache.invalidate()


def test_missing_snapshot_computes_live_and_stores_it():
    home_cache.invalidate()
    with patch.object(home_cache, "snapshot_read", return_value=None), \
         patch.object(home_cache, "snapshot_write") as w:
        out = home_cache.get_or_snapshot(UID, DAY, lambda: {"from": "live"})
    assert out == {"from": "live"}
    w.assert_called_once_with(UID, DAY, {"from": "live"})
    home_cache.invalidate()


def test_second_call_hits_in_process_cache_not_db():
    home_cache.invalidate()
    with patch.object(home_cache, "snapshot_read", return_value={"n": 1}) as r:
        home_cache.get_or_snapshot(UID, DAY, lambda: {"n": 2})
        home_cache.get_or_snapshot(UID, DAY, lambda: {"n": 2})
    assert r.call_count == 1
    home_cache.invalidate()


def test_sync_finish_drops_snapshot_for_that_user():
    from backend.services import sync_jobs

    with patch.object(home_cache, "snapshot_drop") as d:
        sync_jobs._drop_home_cache(UID)
    d.assert_called_once_with(UID)
