"""#2337: starting ladder steps from real training only: races never count, reps read from plan, laps, then name."""
from datetime import date
from types import SimpleNamespace as NS

from backend.services import ladder_state as ls

PREFS = {"ftp_w": 300, "threshold_hr": None, "threshold_pace_seconds_per_km": 300}
HR_PREFS = {"ftp_w": None, "threshold_hr": 165, "threshold_pace_seconds_per_km": 300}


def _lap(sec, power=None, km=None, hr=None):
    return NS(duration_seconds=sec, avg_power=power, avg_hr=hr, distance_km=km, split_index=0)


def tempo_5x6():
    """29 Nov Tempo 5 x 6 mins: tempo power, auto-laps split each rep in 3 + 3 min."""
    laps = [_lap(900, 180)]
    for _ in range(5):
        laps += [_lap(180, 285), _lap(180, 285), _lap(90, 150)]
    return laps + [_lap(600, 170)]


def incline_8x2():
    laps = [_lap(900, 180)]
    for _ in range(8):
        laps += [_lap(120, 340), _lap(60, 150)]
    return laps + [_lap(600, 170)]


def test_29_nov_tempo_is_5x6_threshold_not_2x5():
    rep = ls.detect_work_reps(tempo_5x6(), PREFS, name="Tempo 5 x 6 mins")
    assert rep["reps"] == 5 and rep["rep_seconds"] == 360
    assert ls.structure_slot(rep) == "threshold"


def test_tempo_5_min_reps_are_threshold_not_intervals():
    rep = {"reps": 5, "rep_seconds": 300, "ratio": 0.95, "work_seconds": 1500}
    assert ls.structure_slot(rep) == "threshold"


def test_16_dec_incline_is_8x2_intervals():
    rep = ls.detect_work_reps(incline_8x2(), PREFS, name="Intervals 8 x 2 mins x Incline 3%")
    assert rep["reps"] == 8 and rep["rep_seconds"] == 120
    assert ls.structure_slot(rep) == "intervals"


def test_name_never_overrides_laps_when_they_disagree():
    rep = ls.detect_work_reps(incline_8x2(), PREFS, name="Tempo 5 x 6 mins")
    assert rep["reps"] == 8


def test_planned_structure_wins():
    rep = ls.detect_work_reps(incline_8x2(), PREFS, planned={"ladder_step": "T4"})
    assert rep["reps"] == 5 and rep["rep_seconds"] == 360 and ls.structure_slot(rep) == "threshold"


def test_treadmill_without_power_uses_hr_not_flat_pace():
    # treadmill: flat pace says easy everywhere; heart rate shows the work reps
    laps = [_lap(600, hr=120, km=1.6)]
    for _ in range(6):
        laps += [_lap(180, hr=170, km=0.6), _lap(90, hr=130, km=0.2)]
    rep = ls.detect_work_reps(laps, HR_PREFS, name="Treadmill incline reps")
    assert rep["reps"] == 6 and rep["rep_seconds"] == 180


def test_race_detection():
    wid = "w1"
    w = NS(id=wid, workout_type="run", run_subtype=None, workout_date=date(2026, 11, 1), distance_km=21.1)
    assert ls._is_race(NS(**{**w.__dict__, "workout_type": "race"}), [])
    assert ls._is_race(w, [NS(workout_id=wid, addon_workout_id=None, race_date=date(2026, 1, 1), distance_km=None)])
    assert ls._is_race(w, [NS(workout_id=None, addon_workout_id=None, race_date=date(2026, 11, 1), distance_km=21.0975)])
    assert not ls._is_race(w, [NS(workout_id=None, addon_workout_id=None, race_date=date(2026, 11, 2), distance_km=21.0975)])


def _suggest(workouts, splits_by, races):
    allsp = [sp for sps in splits_by.values() for sp in sps]

    class Q:
        def __init__(self, rows): self.rows = rows
        def filter(self, *a, **k): return self
        def order_by(self, *a, **k): return self
        def first(self): return NS(**PREFS)
        def all(self): return self.rows

    class S:
        def query(self, model, *a):
            n = getattr(model, "__name__", "")
            return Q({"Workout": workouts, "WorkoutSplit": allsp, "Race": races}.get(n, []))

    for wid, sps in splits_by.items():
        for i, sp in enumerate(sps):
            sp.workout_id, sp.split_index = wid, i
    return ls.starting_step_suggestion(S(), "u", date(2026, 12, 21))


def test_bangsaen21_race_is_not_used_and_others_are_listed():
    def w(i, d, name, dist, typ="run"):
        return NS(id=i, workout_date=d, name=name, run_subtype=None, workout_type=typ, distance_km=dist)
    ws = [w(1, date(2026, 11, 29), "Tempo 5 x 6 mins", 14), w(2, date(2026, 12, 16), "Intervals 8 x 2 mins x Incline 3%", 9),
          w(3, date(2026, 12, 6), "Bangsaen21", 21.1)]
    race_laps = [_lap(1500, 330), _lap(1500, 330)]  # hard half marathon, two big laps
    races = [NS(workout_id=None, addon_workout_id=None, race_date=date(2026, 12, 6), distance_km=21.0975)]
    out = _suggest(ws, {1: tempo_5x6(), 2: incline_8x2(), 3: race_laps}, races)
    names = [s["name"] for sl in out.values() for s in sl["sessions"]]
    assert "Bangsaen21" not in names
    assert out["threshold"]["sessions"][0]["reps"] == "5 × 6 min"
    assert out["intervals"]["sessions"][0]["reps"] == "8 × 2 min"


def test_no_usable_session_says_so_and_starts_first_step():
    out = _suggest([], {}, [])
    assert out["threshold"]["sessions"] == [] and "no usable" in out["threshold"]["basis"]
    assert out["threshold"]["step"] == ls.step_ids("threshold")[0]


def _km_laps(secs_power):
    return [_lap(s, p, km=1.0) for s, p in secs_power] + [_lap(30, 130, km=0.04)]


def test_uat_29_nov_km_autolaps_read_from_name_as_5x6_threshold():
    laps = _km_laps([(432, 229), (436, 224), (626, 152), (411, 235), (300, 319), (397, 245), (387, 249),
                     (307, 313), (393, 246), (457, 211), (401, 239), (448, 217)])
    rep = ls.detect_work_reps(laps, {"ftp_w": 297, "threshold_hr": 150, "threshold_pace_seconds_per_km": 360},
                              name="Tempo 5 x 6 mins")
    assert rep["reps"] == 5 and rep["rep_seconds"] == 360 and ls.structure_slot(rep) == "threshold"


def test_uat_16_dec_km_autolaps_read_from_name_as_8x2_intervals():
    laps = _km_laps([(449, 216), (470, 205), (471, 216), (467, 230), (467, 230), (470, 228), (467, 231), (527, 192)])
    rep = ls.detect_work_reps(laps, {"ftp_w": 297, "threshold_hr": 150, "threshold_pace_seconds_per_km": 360},
                              name="Intervals 8 x 2 mins x Incline 3%")
    assert rep["reps"] == 8 and rep["rep_seconds"] == 120 and ls.structure_slot(rep) == "intervals"


def test_name_forms_other_orders_and_decimals():
    assert ls._name_reps("Tempo 6 mins x 3") == (3, 360.0)
    assert ls._name_reps("Intervals 8 x 1.30 mins Incline 4%") == (8, 90)
