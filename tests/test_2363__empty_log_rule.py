"""#2363: the empty-log rule, no database. A log with no completed set raises before anything is resolved or written."""
from unittest.mock import MagicMock

import pytest

from backend.services import mobile_sync as ms


def _ex(sets):
    return [{"name": "Back squat", "section_id": 1, "section_title": "Main", "section_format": "straight", "sets": sets}]


def test_helper_counts_done_sets():
    assert not ms._has_completed_set([])
    assert not ms._has_completed_set(_ex([{"reps": 5, "kg": 70}]))
    assert ms._has_completed_set(_ex([{"reps": 5, "done_reps": 5, "done_at": "2026-12-24T01:00:00Z"}]))
    assert ms._has_completed_set(_ex([{"time_s": 40, "done_time_s": 40}]))  # timed only
    assert ms._has_completed_set(_ex([{"reps": 12, "done_reps": 12}]))  # bodyweight, no kg


def test_apply_rejects_empty_log_before_touching_the_plan():
    session = MagicMock()
    with pytest.raises(ValueError, match="No completed set"):
        ms._apply_session_log(session, "u1", {"session_id": "x", "exercises": _ex([{"reps": 5, "kg": 70}])})
    with pytest.raises(ValueError, match="No completed set"):
        ms._apply_session_log(session, "u1", {"session_id": "x", "exercises": []})
    session.get.assert_not_called()
    session.add.assert_not_called()


def test_reject_maps_to_rejected_mutation():
    session = MagicMock()
    with pytest.raises(ms._Rejected):
        ms._log_session(session, "u1", {"exercises": _ex([{"reps": 5}])}, None)
