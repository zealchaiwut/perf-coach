"""#2206: requeue_stale throttled; off-window idle interval; fake clock, no DB."""
from datetime import datetime
from unittest.mock import patch

import backend.worker_app as w
from backend.services.queue_window import BANGKOK_TZ


def _reset():
    w._last_requeue_at = None


def test_requeue_once_per_interval_claim_every_tick():
    _reset()
    t = [1000.0]
    with patch.object(w.job_queue, "requeue_stale") as rq, \
         patch.object(w.job_queue, "claim_next", return_value=None) as cn, \
         patch.object(w, "QUEUE_REQUEUE_STALE_INTERVAL_SECONDS", 300), \
         patch.object(w.time, "monotonic", lambda: t[0]):
        for _ in range(3):
            w._poll_once()
            t[0] += 100
        assert cn.call_count == 3
        assert rq.call_count == 1
        t[0] += 300
        w._poll_once()
        assert rq.call_count == 2 and cn.call_count == 4


def test_offwindow_interval_used_outside_windows():
    noon = datetime(2026, 12, 15, 12, 0, tzinfo=BANGKOK_TZ)
    night = datetime(2026, 12, 15, 3, 0, tzinfo=BANGKOK_TZ)
    with patch.dict("os.environ", {"QUEUE_POLL_FAST_WINDOWS": "10:00-13:00"}), \
         patch.object(w, "QUEUE_POLL_FAST_INTERVAL_SECONDS", 20), \
         patch.object(w, "QUEUE_POLL_IDLE_INTERVAL_SECONDS", 300), \
         patch.object(w, "QUEUE_POLL_OFFWINDOW_INTERVAL_SECONDS", 900):
        assert w._idle_wait_seconds(noon) == 20
        assert w._idle_wait_seconds(night) == 900


def test_offwindow_does_not_oversleep_window_start():
    near = datetime(2026, 12, 15, 9, 59, tzinfo=BANGKOK_TZ)
    with patch.dict("os.environ", {"QUEUE_POLL_FAST_WINDOWS": "10:00-13:00"}), \
         patch.object(w, "QUEUE_POLL_OFFWINDOW_INTERVAL_SECONDS", 900):
        assert w._idle_wait_seconds(near) == 60


def test_zero_disables_idle_ticks_until_next_window():
    night = datetime(2026, 12, 15, 3, 0, tzinfo=BANGKOK_TZ)
    with patch.dict("os.environ", {"QUEUE_POLL_FAST_WINDOWS": "10:00-13:00"}), \
         patch.object(w, "QUEUE_POLL_OFFWINDOW_INTERVAL_SECONDS", 0):
        assert w._idle_wait_seconds(night) == 7 * 3600


def test_defaults_unchanged():
    assert w.QUEUE_POLL_OFFWINDOW_INTERVAL_SECONDS == w.QUEUE_POLL_IDLE_INTERVAL_SECONDS
    assert w.QUEUE_REQUEUE_STALE_INTERVAL_SECONDS == 300
    with patch.dict("os.environ", {"QUEUE_POLL_FAST_WINDOWS": ""}):
        assert w._idle_wait_seconds() == w.QUEUE_POLL_IDLE_INTERVAL_SECONDS
