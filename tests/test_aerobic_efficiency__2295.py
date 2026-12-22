"""#2295 aerobic efficiency owner: run qualification, weekly series, env split."""
from datetime import date
from types import SimpleNamespace as NS

from backend.services import aerobic_efficiency as ae

PREFS = {"ftp_w": 300, "threshold_hr": 170, "threshold_pace_seconds_per_km": 270}


def run(i, d, dur=3600, subtype=None, tm=False, power=200, hr=140, easy=55, **kw):
    return NS(id=i, workout_date=d, workout_type="run", run_subtype=subtype, duration_seconds=dur,
              avg_hr=hr, avg_power=power, distance_km=9.0, easy_minutes=easy, zone2_minutes=None,
              flat_equivalent_pace=300.0 if tm else None, decoupling_percent=kw.get("dec"))


def lap(power, hr=140, dur=600, km=1.7):
    return NS(avg_power=power, avg_hr=hr, duration_seconds=dur, distance_km=km)


EASY = [lap(200), lap(202), lap(198)]


def test_steady_easy_run_qualifies():
    assert ae.is_qualifying_run(run(1, date(2027, 3, 1)), EASY, PREFS)


def test_short_run_excluded():
    assert not ae.is_qualifying_run(run(1, date(2027, 3, 1), dur=25 * 60, easy=24), EASY, PREFS)


def test_race_and_interval_subtypes_excluded():
    assert not ae.is_qualifying_run(run(1, date(2027, 3, 1), subtype="race"), EASY, PREFS)
    assert not ae.is_qualifying_run(run(1, date(2027, 3, 1), subtype="intervals"), EASY, PREFS)


def test_interval_laps_excluded():
    laps = EASY + [lap(330, hr=170)]  # 1.10 of FTP -> hard
    assert not ae.is_qualifying_run(run(1, date(2027, 3, 1)), laps, PREFS)


def test_interval_laps_excluded_without_thresholds_via_pace_spread():
    laps = [lap(None, dur=600, km=1.7), lap(None, dur=300, km=1.5)]
    assert not ae.is_qualifying_run(run(1, date(2027, 3, 1)), laps, {})


def test_not_mostly_easy_excluded():
    assert not ae.is_qualifying_run(run(1, date(2027, 3, 1), easy=30), EASY, PREFS)


def test_efficiency_factor_power_and_speed_fallback():
    assert ae.efficiency_factor(run(1, date(2027, 3, 1), power=200, hr=100)) == 2.0
    r = run(1, date(2027, 3, 1), power=None, hr=100)
    assert ae.efficiency_factor(r) == round((9000 / 3600) / 100 * 100, 3)


def test_weekly_series_split_treadmill_vs_outdoor():
    runs = [run(1, date(2027, 3, 1), tm=True), run(2, date(2027, 3, 3), tm=True, hr=144),
            run(3, date(2027, 3, 2)), run(4, date(2027, 3, 4), subtype="race", tm=True)]
    sp = {r.id: EASY for r in runs}
    out = ae.compute_series(runs, sp, PREFS, None, 200.0, date(2027, 2, 1), date(2027, 4, 1))
    assert len(out["treadmill"]) == 1 and out["treadmill"][0]["runs"] == 2  # race dropped
    assert out["treadmill"][0]["hr_at_reference"] == 140.0  # from steady laps within 5% of 200 W
    assert len(out["outdoor"]) == 1


def test_outdoor_only_user_gets_outdoor_series_only():
    runs = [run(1, date(2027, 3, 1)), run(2, date(2027, 3, 9))]
    out = ae.compute_series(runs, {1: EASY, 2: EASY}, PREFS, None, 200.0, date(2027, 2, 1), date(2027, 4, 1))
    assert out["treadmill"] == []
    assert [p["week_start"] for p in out["outdoor"]] == ["2027-03-01", "2027-03-08"]


def test_long_run_drift_reuses_stored_decoupling():
    runs = [run(1, date(2027, 3, 6), dur=7200, easy=110, dec=4.2)]
    out = ae.compute_series(runs, {1: EASY}, PREFS, None, 200.0, date(2027, 2, 1), date(2027, 4, 1))
    assert out["long_run_drift"][0]["decoupling_percent"] == 4.2
