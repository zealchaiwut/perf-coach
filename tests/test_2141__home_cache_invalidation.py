"""#2141: v2 snapshot key + every Home-changing write invalidates."""
from backend.services import home_cache

WRITES = [
    ("POST", "/api/workouts"), ("PATCH", "/api/workouts/abc"), ("DELETE", "/api/workouts/abc"),
    ("POST", "/api/workouts/abc/review"),
    ("POST", "/api/planned-sessions"), ("PATCH", "/api/planned-sessions/abc"),
    ("DELETE", "/api/planned-sessions/abc"), ("POST", "/api/planned-sessions/abc/match"),
    ("POST", "/api/week-draft"),
    ("POST", "/api/races"), ("PUT", "/api/races/abc"), ("PATCH", "/api/races/abc"), ("DELETE", "/api/races/abc"),
    ("PATCH", "/api/body-log"),
    ("POST", "/api/weight-entries"), ("PUT", "/api/weight-entries/by-date"),
    ("PATCH", "/api/weight-entries/abc"), ("DELETE", "/api/weight-entries/abc"),
    ("POST", "/api/daily-metrics"), ("PUT", "/api/daily-metrics/u/2026-12-12"),
    ("PATCH", "/api/weekly-check-in"), ("POST", "/api/weekly-check-in/apply-paste"),
    ("PUT", "/api/performance/anchor-lifts"),
    ("POST", "/api/strength-sessions"), ("PATCH", "/api/strength-sessions/abc"),
    ("POST", "/api/strava/sync"), ("POST", "/api/sync/finished"),
]


def test_every_home_write_invalidates():
    missing = [(m, p) for m, p in WRITES if not home_cache.should_invalidate(m, p)]
    assert missing == []


def test_reads_do_not_invalidate():
    assert not home_cache.should_invalidate("GET", "/api/planned-sessions")
    assert not home_cache.should_invalidate("GET", "/api/home/revamp")


def test_v4_uses_new_key_and_drop_covers_both():
    assert home_cache.SNAPSHOT_KEY == "derived:home:v2"
    assert home_cache.LEGACY_SNAPSHOT_KEY == "derived:home:v1"
