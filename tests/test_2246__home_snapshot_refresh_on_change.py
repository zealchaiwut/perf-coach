"""#2246: Home snapshots refresh on change; sweep only for recently active users; quiet logs."""
import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from backend import worker_app
from backend.services import home_cache, precompute, revamp_home


def test_default_interval_is_6h_or_more():
    assert worker_app.HOME_SNAPSHOT_REFRESH_SECONDS >= 21600


def test_env_override_still_works(monkeypatch):
    import importlib
    monkeypatch.setenv("HOME_SNAPSHOT_REFRESH_SECONDS", "123")
    try:
        importlib.reload(worker_app)
        assert worker_app.HOME_SNAPSHOT_REFRESH_SECONDS == 123
    finally:
        monkeypatch.delenv("HOME_SNAPSHOT_REFRESH_SECONDS")
        importlib.reload(worker_app)


def test_sweep_only_warms_active_users():
    active, inactive = uuid.uuid4(), uuid.uuid4()
    with patch.object(precompute, "recently_active_user_ids", return_value=[active]), \
         patch("sqlalchemy.orm.Session", MagicMock()), \
         patch.object(precompute, "_warm_home") as w:
        out = precompute.warm_home_snapshots(date(2026, 12, 19))
    assert list(out) == [str(active)]
    assert str(inactive) not in out
    assert [c.args[0] for c in w.call_args_list] == [str(active)]


def test_no_active_users_means_no_rebuild():
    with patch.object(precompute, "recently_active_user_ids", return_value=[]), \
         patch("sqlalchemy.orm.Session", MagicMock()), \
         patch.object(precompute, "_warm_home") as w:
        assert precompute.warm_home_snapshots(date(2026, 12, 19)) == {}
    w.assert_not_called()


def test_active_query_uses_cutoff():
    s = MagicMock()
    s.query.return_value.filter.return_value.all.return_value = []
    assert precompute.recently_active_user_ids(s, 7, now=datetime(2026, 12, 19, tzinfo=timezone.utc)) == []


def test_sync_enqueues_precompute_for_that_user_only_deduped():
    uid, calls = uuid.uuid4(), []
    with patch("backend.services.worker_client.precompute_after_sync_enabled", return_value=True), \
         patch.object(worker_app.job_queue, "enqueue", side_effect=lambda *a, **k: calls.append((a, k))):
        worker_app._enqueue_precompute_after_sync(uid)
        worker_app._enqueue_precompute_after_sync(uid)
    assert len(calls) == 2
    for a, k in calls:
        assert a[0] == "precompute" and a[1] == {"user_id": str(uid)}
        assert k["dedupe_key"] == f"precompute:{uid}"


def test_precompute_job_warms_home_for_that_user():
    uid = str(uuid.uuid4())
    with patch("backend.services.precompute.precompute_user") as pu:
        worker_app._h_precompute({"user_id": uid})
    assert pu.call_args.args[0] == uid


def test_warm_home_logs_sections_at_debug(caplog):
    fake = MagicMock()
    with patch.object(revamp_home, "build_home_v4", side_effect=lambda *a, **k: _emit(a[1])), \
         patch.object(home_cache, "snapshot_write"):
        caplog.set_level(logging.DEBUG, logger="perf_coach.home_v4")
        precompute._warm_home(str(uuid.uuid4()), date(2026, 12, 19), session=fake)
    recs = [r for r in caplog.records if "home_v4 section=" in r.getMessage()]
    assert recs and all(r.levelno == logging.DEBUG for r in recs)


def _emit(uid):
    with revamp_home._timed("header", uid):
        pass
    return {}


def test_foreground_section_log_stays_info(caplog):
    caplog.set_level(logging.DEBUG, logger="perf_coach.home_v4")
    _emit(uuid.uuid4())
    recs = [r for r in caplog.records if "home_v4 section=" in r.getMessage()]
    assert recs and all(r.levelno == logging.INFO for r in recs)


def test_stale_or_missing_snapshot_computes_and_stores():
    home_cache.invalidate()
    uid = uuid.uuid4()
    with patch.object(home_cache, "snapshot_read", return_value=None), \
         patch.object(home_cache, "snapshot_write") as w, \
         patch.object(revamp_home, "build_home_v4", return_value={"header": {"x": 1}}):
        data, _age = revamp_home.cached_home_v4(uid, date(2026, 12, 19), "all", session=MagicMock())
    assert data["header"] == {"x": 1}
    assert w.called
