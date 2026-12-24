"""#2354 AC: stored series == compute_load_curves(daily_tss_series) every day (within 0.1) over two years,
even after a late edit; fitness never falls on a day whose TSS is above the fitness value."""
from datetime import date, timedelta

from sqlalchemy import text

from backend.db import engine
from backend.services.training_load import compute_load_curves, daily_tss_series, get_snapshot_series
from tests.test_2354__dedupe_fixtures import add_run, client, test_user  # noqa: F401

START = date(2024, 1, 1)
END = date(2025, 12, 31)


def _seed(uid):
    d = START
    rows = []
    while d <= END:
        if d.weekday() not in (2, 6):
            rows.append({"u": uid, "d": d, "n": "r", "t": "run", "tss": 40 + (d.toordinal() * 7) % 90})
        d += timedelta(days=1)
    with engine.begin() as c:
        c.execute(text("INSERT INTO workouts (user_id, workout_date, name, workout_type, tss, tss_source) "
                       "VALUES (:u,:d,:n,:t,:tss,'hr')"), rows)


def _fresh(uid):
    first = date(2024, 1, 1)
    return {c["date"]: c for c in compute_load_curves(daily_tss_series(str(uid), first, END), 42, 7)}


def test_stored_series_equals_fresh_every_day(client, test_user):
    _seed(test_user)
    uid = str(test_user)
    # Seed the cache from a SHORT window first, the way separate callers did, then ask for everything.
    get_snapshot_series(uid, date(2025, 12, 1), date(2025, 12, 10))
    got = get_snapshot_series(uid, START, END)
    fresh = _fresh(test_user)
    assert len(got) == (END - START).days + 1
    assert max(abs(g["ctl"] - fresh[g["date"]]["ctl"]) for g in got) <= 0.1
    assert max(abs(g["atl"] - fresh[g["date"]]["atl"]) for g in got) <= 0.1
    for g in got[1:]:
        pass
    by = {g["date"]: g for g in got}
    for d, g in by.items():
        prev = by.get(d - timedelta(days=1))
        if prev and g["tss"] > prev["ctl"]:
            assert g["ctl"] >= prev["ctl"]       # rises on a day harder than fitness
        if prev and g["tss"] == 0:
            assert g["ctl"] < prev["ctl"] or prev["ctl"] == 0   # falls on a rest day


def test_late_edit_refreshes_all_later_days(client, test_user):
    _seed(test_user)
    uid = str(test_user)
    get_snapshot_series(uid, START, END)
    with engine.begin() as c:
        c.execute(text("UPDATE workouts SET tss = tss + 100, updated_at = now() WHERE user_id=:u AND workout_date=:d"),
                  {"u": test_user, "d": date(2025, 6, 1)})
    got = get_snapshot_series(uid, START, END)
    fresh = _fresh(test_user)
    assert max(abs(g["ctl"] - fresh[g["date"]]["ctl"]) for g in got) <= 0.1
