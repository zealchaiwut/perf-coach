"""#2068 — UAT test-athlete seed (no live HTTP, no real DB writes)."""
import importlib.util
from datetime import date
from pathlib import Path

import pytest

_p = Path(__file__).resolve().parent.parent / "scripts" / "seed_uat_test_athlete.py"
_spec = importlib.util.spec_from_file_location("seed_uat_test_athlete", _p)
seed = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(seed)

TODAY = date(2026, 12, 9)


@pytest.mark.parametrize("env", [None, "", "prd", "local"])
def test_refuses_when_not_uat(monkeypatch, env, capsys):
    if env is None:
        monkeypatch.delenv("APP_ENV", raising=False)
    else:
        monkeypatch.setenv("APP_ENV", env)
    assert seed.main() == 1
    assert "APP_ENV" in capsys.readouterr().err


def test_athlete_name_matches_test_login():
    from backend.routers.test_login import TEST_ATHLETE_NAME
    assert seed.ATHLETE_NAME == TEST_ATHLETE_NAME


def test_about_12_weeks_of_runs_ending_before_today():
    runs = seed.build_run_specs(TODAY)
    assert 40 <= len(runs) <= 60
    assert all(r["date"] < TODAY for r in runs)
    assert (TODAY - runs[0]["date"]).days >= 7 * 11


def test_specs_deterministic_and_relative_to_today():
    a = seed.build_run_specs(TODAY)
    assert a == seed.build_run_specs(TODAY)
    shifted = seed.build_run_specs(date(2026, 12, 16))
    assert shifted[-1]["date"] > a[-1]["date"]


def test_ids_deterministic():
    assert seed._id("race") == seed._id("race")
    assert seed._id("plan", TODAY) != seed._id("plan", date(2026, 12, 10))


def test_seed_runs_against_fake_session_and_counts_stable():
    """Row counts are a pure function of `today` (idempotency without a DB)."""
    from unittest.mock import MagicMock

    def run():
        s = MagicMock()
        s.execute.return_value.scalar_one_or_none.return_value = None
        return seed.seed(s, TODAY)

    a, b = run(), run()
    assert a == b
    assert a["planned_sessions"] == 7 and a["races"] == 1
    assert a["personal_records"] == 3 and a["weights"] > 20
    assert a["strava"] == a["stryd"] == a["workouts"]
