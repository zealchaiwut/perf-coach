"""#2357 (BB-4) the five readiness checks, the verdict, the long-run rule and the weather field. Pure, in-process."""
from types import SimpleNamespace
from pathlib import Path

from backend.services import race_readiness_checks as rc
from backend.services import race_warnings as rw


def st(c):
    return c["status"]


# AC Fitness: ready at or above the reference, watch up to 10% lower, else not ready; no earlier race: compare with today
def test_fitness_states_and_edges():
    assert st(rc.fitness_check(60, 60, "Bangsaen42")) == "ready"
    assert st(rc.fitness_check(61, 60, "Bangsaen42")) == "ready"
    assert st(rc.fitness_check(54, 60, "Bangsaen42")) == "watch"       # exactly 10% lower
    assert st(rc.fitness_check(53.9, 60, "Bangsaen42")) == "not_ready"
    assert "Bangsaen42" in rc.fitness_check(59, 60, "Bangsaen42")["text"]


def test_fitness_missing_data():
    assert st(rc.fitness_check(None, 60, "today")) == "watch"
    c = rc.fitness_check(50, None, "today")
    assert st(c) == "ready" and c["value"] == 50 and "Nothing to compare" in c["text"]


# AC Freshness: A +5..+25, B from 0, not checked for a C race run easy
def test_freshness_a_race_range_and_edges():
    assert st(rc.freshness_check(5, "A", None)) == "ready"
    assert st(rc.freshness_check(25, "A", None)) == "ready"
    assert st(rc.freshness_check(4.9, "A", None)) == "watch"
    assert st(rc.freshness_check(25.1, "A", None)) == "watch"
    assert st(rc.freshness_check(-10, "A", None)) == "not_ready"
    assert st(rc.freshness_check(40, "A", None)) == "not_ready"


def test_freshness_b_race_ready_from_zero_with_no_upper_limit():
    assert st(rc.freshness_check(0, "B", None)) == "ready"
    assert st(rc.freshness_check(60, "B", None)) == "ready"
    assert st(rc.freshness_check(-0.1, "B", None)) == "watch"
    assert st(rc.freshness_check(-20, "B", None)) == "not_ready"


def test_freshness_not_checked_for_c_race_run_easy():
    c = rc.freshness_check(-30, "C", 6)
    assert st(c) == "neutral" and "Not checked" in c["text"]
    assert st(rc.freshness_check(-30, "C", 7)) != "neutral"   # a C race run hard is checked
    assert st(rc.freshness_check(-30, "C", None)) != "neutral"  # effort unknown: checked


def test_freshness_missing_projection():
    assert st(rc.freshness_check(None, "A", None)) == "watch"


# AC Long runs: against the ladder's longest_run_km; races only when run easy at RPE 6 or lower
def test_target_comes_from_goal_ladder_owner():
    from backend.services.goal_ladder import step_checkpoints

    for km in (42.195, 21.1, 10):
        assert rc.longest_run_target_km(km) == step_checkpoints(1, est_sec=0, ref_ctl=None, index=0, count=1, distance_km=km)["longest_run_km"]
    assert rc.longest_run_target_km(None) is None


def test_long_runs_states():
    assert st(rc.long_runs_check(32, 31.6)) == "ready"
    assert st(rc.long_runs_check(28.5, 31.6)) == "watch"        # 90 percent
    assert st(rc.long_runs_check(20, 31.6)) == "not_ready"
    assert st(rc.long_runs_check(None, 31.6)) == "not_ready"
    assert st(rc.long_runs_check(10, None)) == "neutral"


def w(kind="run", sub=None):
    return SimpleNamespace(workout_type=kind, run_subtype=sub)


def test_races_count_as_long_runs_only_when_run_easy():
    assert rc.counts_as_long_run(w("run"), None)
    assert rc.counts_as_long_run(w("race"), 6)
    assert not rc.counts_as_long_run(w("race"), 7)
    assert not rc.counts_as_long_run(w("race"), None)           # unknown effort: not counted
    assert not rc.counts_as_long_run(w("run", "race"), 9)
    assert rc.counts_as_long_run(w("run", "race"), 5)


def test_goal_ladder_uses_the_same_rule():
    src = Path("backend/services/goal_ladder.py").read_text()
    assert "run_km_rows" in src and "Workout.distance_km)\n            .filter(Workout.user_id == user_id, Workout.workout_date >= since" not in src


# AC Races nearby: the result of the warning rules
def test_races_nearby_states():
    assert st(rc.races_nearby_check([])) == "ready"
    assert st(rc.races_nearby_check([{"level": "amber", "text": "a"}])) == "watch"
    c = rc.races_nearby_check([{"level": "amber", "text": "a"}, {"level": "red", "text": "r"}])
    assert st(c) == "not_ready" and c["text"] == "r"


# AC Weather: not set neutral and does not count; hot is watch
def test_weather_states():
    assert st(rc.weather_check(None)) == "neutral"
    assert st(rc.weather_check("cool")) == "ready" and st(rc.weather_check("mild")) == "ready"
    assert st(rc.weather_check("hot")) == "watch"
    assert st(rc.weather_check("sleet")) == "neutral"


def test_weather_not_set_does_not_count():
    checks = [rc.weather_check(None), rc.fitness_check(60, 60, "x")]
    v = rc.verdict_for(checks)
    assert v["counted"] == 1 and v["ready_count"] == 1


# AC: ready count, next step, verdict never better than the worst check; no total score
def test_verdict_is_never_better_than_the_worst_check():
    ok = rc.fitness_check(60, 60, "x")
    watch = rc.weather_check("hot")
    bad = rc.long_runs_check(5, 30)
    assert rc.verdict_for([ok, ok])["verdict"] == "Ready"
    assert rc.verdict_for([ok, watch])["verdict"] == "On the way"
    assert rc.verdict_for([ok, watch, bad])["verdict"] == "Not ready"
    assert rc.verdict_for([ok, bad])["ready_count"] == 1


def test_next_step_prefers_a_not_ready_check_in_order():
    bad_long = rc.long_runs_check(5, 30)
    watch_w = rc.weather_check("hot")
    assert rc.verdict_for([watch_w, bad_long])["next_step"] == bad_long["next_step"]
    assert rc.verdict_for([watch_w])["next_step"] == watch_w["next_step"]
    assert rc.verdict_for([rc.fitness_check(60, 60, "x")])["next_step"] is None


def test_no_total_score_in_the_output():
    out = rc.assemble(projected_ctl=60, reference_ctl=60, reference_label="x", projected_tsb=10, priority="A", planned_rpe=None,
                      longest_km=33, distance_km=42.195, warnings=[], expected_weather=None)
    assert [c["key"] for c in out["checks"]] == list(rc.CHECK_ORDER)
    assert not any("score" in k for k in out) and set(out) >= {"checks", "verdict", "ready_count", "next_step"}
    assert out["verdict"] == "Ready" and out["ready_count"] == 4
    assert all(set(c) >= {"status", "text", "value"} for c in out["checks"])


def test_all_checks_with_missing_data_do_not_crash():
    out = rc.assemble(projected_ctl=None, reference_ctl=None, reference_label="today", projected_tsb=None, priority=None,
                      planned_rpe=None, longest_km=None, distance_km=None, warnings=[], expected_weather=None)
    assert out["verdict"] in ("On the way", "Not ready", "Ready")


def test_similar_distance_and_reference_race():
    assert rc.similar_distance(21.1, 21.0) and not rc.similar_distance(10, 21.1) and not rc.similar_distance(None, 5)
    races = [{"id": "a", "race_date": "2026-01-01", "distance_km": 21.1, "actual_time_seconds": 7000, "name": "A"},
             {"id": "b", "race_date": "2026-03-01", "distance_km": 21.0, "actual_time_seconds": 6900, "name": "B"},
             {"id": "c", "race_date": "2026-04-01", "distance_km": 10, "actual_time_seconds": 3000, "name": "C"},
             {"id": "d", "race_date": "2026-05-01", "distance_km": 21.1, "actual_time_seconds": None, "name": "D"}]
    me = {"id": "z", "race_date": "2026-06-01", "distance_km": 21.1}
    assert rc.reference_race(races, me)["id"] == "b"
    assert rc.reference_race([], me) is None


# AC: weather field on the race
def test_race_has_expected_weather_field_and_api_accepts_it():
    m = Path("backend/models.py").read_text()
    assert "expected_weather = Column(String(10)" in m
    main = Path("backend/main.py").read_text()
    assert main.count('expected_weather: Optional[Literal["cool", "mild", "hot"]]') == 2


def test_readiness_endpoint_extended_not_duplicated():
    main = Path("backend/main.py").read_text()
    assert main.count('@app.get("/api/races/{race_id}/readiness")') == 1
    assert 'response["readiness"]' in main


def test_uses_one_warning_owner():
    assert "race_warnings" in Path("backend/services/race_readiness_checks.py").read_text()
    assert rw.warnings_for  # the add-race form, the races card and readiness all call this module
