"""#2400 — Garmin: never ask for or store sleep, resting HR, HRV or steps. Made-up payload."""
from backend.services import garmin


def test_wellness_summary_types_never_requested():
    asked = garmin.requested_summary_types(["activities", "sleeps", "dailies", "hrv", "activityDetails"])
    assert asked == ["activities", "activityDetails"]


def test_wellness_fields_stripped_from_answer():
    answer = {
        "summaryId": "made-up-1",
        "activityType": "RUNNING",
        "durationInSeconds": 1800,
        "steps": 4200,
        "restingHeartRateInBeatsPerMinute": 48,
        "nested": {"hrvValue": 70, "distanceInMeters": 5000, "sleepDurationInSeconds": 25000},
        "laps": [{"totalSteps": 10, "lap": 1}],
    }
    out = garmin.strip_wellness_fields(answer)
    assert out == {
        "summaryId": "made-up-1",
        "activityType": "RUNNING",
        "durationInSeconds": 1800,
        "nested": {"distanceInMeters": 5000},
        "laps": [{"lap": 1}],
    }
    assert "steps" in answer  # input untouched


def test_garmin_access_is_read_only():
    import inspect
    src = inspect.getsource(garmin)
    assert "requests.post" not in src and "requests.put" not in src and "requests.delete" not in src
