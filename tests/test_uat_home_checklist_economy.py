"""Two errors seen with real data: the check-in checklist sources were refused by the
database, and the economy breakdown failed on a raw value with several numbers."""
import re
from pathlib import Path
from unittest.mock import patch

from backend.models import Habit
from backend.services import axis_breakdown, checkin_checklist

ROOT = Path(__file__).resolve().parents[1]


def _model_rule() -> str:
    return next(str(c.sqltext) for c in Habit.__table__.constraints if c.name == "ck_habits_auto_fill_source")


def test_every_checklist_source_is_allowed_by_model_and_migration():
    migration = (ROOT / "alembic/versions/a3c1d97e5b20_habit_checkin_sources.py").read_text()
    for item in checkin_checklist.ITEMS:
        src = f"'{checkin_checklist._SRC % item}'"
        assert src in _model_rule() and src in migration, src


def test_model_and_migration_list_the_same_sources():
    migration = (ROOT / "alembic/versions/a3c1d97e5b20_habit_checkin_sources.py").read_text()
    pat = r"'([a-z_0-9]+\.[a-z_0-9]+)'"
    assert set(re.findall(pat, _model_rule())) == set(re.findall(pat, migration))


def _breakdown(axis, raw):
    axes = {"axes": {axis: {"score": 42.2, "raw": raw}}}
    with patch("backend.services.score_reader.get_axis_scores", return_value=axes):
        return axis_breakdown.build_axis_breakdown(None, None, axis)


def test_economy_breakdown_shows_each_raw_value():
    rows = _breakdown("economy", {"lss_kn_m": 10.123, "gct_ms": 251.0, "form_power_ratio": None})["rows"]
    assert [(r["key"], r["value"]) for r in rows] == [("lss_kn_m", 10.12), ("gct_ms", 251.0), ("score", 42.2)]


def test_single_raw_value_unchanged():
    assert [r["key"] for r in _breakdown("strength", 0.812)["rows"]] == ["raw", "score"]
