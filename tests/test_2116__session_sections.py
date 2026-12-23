"""#2116: every planned session carries schema 2 sections."""
import importlib.util
import pathlib
from datetime import date
from uuid import uuid4

import pytest

from backend.services.coach_week_import import parse_coach_week_line  # noqa: F401
from backend.services.session_schema import validate_session
from backend.services.session_sections import build_session_v2
from backend.services.v3_load_plan import merge_v3_settings
from backend.services.week_draft import draft_week, persist_draft


def _types(v2):
    return [s["type"] for s in v2["sections"]]


def _specs(phase="build"):
    return draft_week(date(2026, 12, 14), phase=phase, training_tss=303,
                      settings=merge_v3_settings({}), races=[])


class _Q:
    def filter(self, *a, **k):
        return self

    def all(self):
        return []


class _Db:
    def __init__(self):
        self.added = []

    def query(self, *_):
        return _Q()

    def add(self, r):
        self.added.append(r)

    def delete(self, r):
        pass

    def flush(self):
        pass


def test_light_strength_has_warmup_main_cooldown_with_named_exercises():
    specs = [s for s in _specs("taper") if s["name"] == "Light strength"]
    assert specs
    db = _Db()
    persist_draft(db, uuid4(), specs)
    v2 = db.added[0].session_v2
    assert _types(v2)[0] == "warmup" and _types(v2)[-1] == "cooldown"
    assert v2["sections"][0]["params"]["minutes"] == 5  # #2346: 5 min warm-up with no heavy lift
    main = v2["sections"][1:-1]
    assert main and all(e["name"] for s in main for e in s["exercises"])
    assert validate_session(v2) == []


def test_plyo_heavy_calf_raise_has_sections():
    specs = [s for s in _specs() if s["session_type"] == "plyo"]
    assert specs
    db = _Db()
    persist_draft(db, uuid4(), specs)
    v2 = db.added[0].session_v2
    names = [e["name"] for s in v2["sections"] for e in s["exercises"]]
    assert "Heavy calf raise" in names
    assert validate_session(v2) == []


def test_every_drafted_session_validates_and_rest_has_none():
    db = _Db()
    persist_draft(db, uuid4(), _specs())
    for r in db.added:
        if r.session_type == "rest":
            assert r.session_v2 is None
        else:
            assert r.session_v2["sections"]
            assert validate_session(r.session_v2) == []


def test_short_sharpener_has_warmup_4x400_cooldown():
    v2 = build_session_v2("run", "Short sharpener 4 × 400 m", {"duration_minutes": 35})
    assert _types(v2) == ["warmup", "interval", "cooldown"]
    p = v2["sections"][1]["params"]
    assert p["rounds"] == 4 and p["work_m"] == 400  # #2322 lean: work as set, km derived
    assert validate_session(v2) == []


def test_intervals_with_pace_and_time_reps():
    v2 = build_session_v2("run", "Intervals 6 × 800 m and 6 × 2 min @ 5:20", None)
    assert v2["sections"][1]["params"]["rounds"] == 6
    v3 = build_session_v2("run", "Intervals", {"run_subtype": "intervals"}, "6 × 2 min @ 5:20")
    assert "pace_target" not in v3["sections"][1]["params"]  # #2322 pace is derived from the zone
    assert v3["sections"][1]["zone"] == "hard" and v3["sections"][1]["kind"] == "reps"
    assert validate_session(v3) == []


def test_easy_45_is_one_main_section():
    v2 = build_session_v2("run", "Easy 45 min", {"run_subtype": "easy", "duration_minutes": 45})
    assert _types(v2) == ["run_main"]
    assert v2["sections"][0]["params"]["minutes"] == 45


def test_coach_notes_kept():
    v2 = build_session_v2("run", "Easy", {"run_subtype": "easy", "duration_minutes": 30},
                          "Keep it conversational")
    assert v2["notes"] == "Keep it conversational"


def test_existing_v2_is_unchanged_and_rest_is_none():
    v2 = {"schema_version": 2, "kind": "strength",
          "sections": [{"type": "straight", "name": "Main", "params": {},
                        "exercises": [{"name": "Squat", "sets": [{"reps": 5}]}]}]}
    assert build_session_v2("strength", "x", v2) is v2
    assert build_session_v2("rest") is None


def test_legacy_exercises_structure_converted():
    v2 = build_session_v2("strength", "Legs", {"exercises": [{"name": "Squat", "sets": 3, "reps": 5}]})
    assert _types(v2) == ["warmup", "straight", "cooldown"]
    assert v2["sections"][1]["exercises"][0]["name"] == "Squat"
    assert validate_session(v2) == []


def test_backfill_converts_drafts_and_is_idempotent_and_reversible():
    from types import SimpleNamespace
    from backend.services import session_sections as ss
    rows = [
        SimpleNamespace(id=1, planned_date=date(2026, 12, 14), session_type="strength", name="Light strength",
                        structure={"exercises": [{"name": "Squat", "sets": 3, "reps": 5}]}, notes="c", session_v2=None, status="draft"),
        SimpleNamespace(id=2, planned_date=date(2026, 12, 15), session_type="rest", name="Rest", structure=None, notes=None, session_v2=None, status="planned"),
        SimpleNamespace(id=3, planned_date=date(2026, 12, 16), session_type="run", name="Short sharpener 4 × 400 m",
                        structure=None, notes=None, session_v2=None, status="planned"),
    ]

    class Q:
        def order_by(self, *_):
            return rows

    class Db:
        def query(self, *_):
            return Q()

        def flush(self):
            pass

        def rollback(self):
            pass

    import backend.models as m
    m_ps = m.PlannedSession
    r = ss.backfill_planned_sessions(Db())
    assert r["converted"] == 2 and r["skipped_count"] == 1
    assert rows[0].session_v2["notes"] == "c"
    assert validate_session({k: v for k, v in rows[2].session_v2.items() if k != "migrated_by"}) == []
    assert ss.backfill_planned_sessions(Db())["converted"] == 0
    assert ss.revert_backfill(Db()) == 2 and rows[0].session_v2 is None


def test_migration_is_new_random_id_with_downgrade():
    p = pathlib.Path("alembic/versions/e55f74ea6de7_backfill_planned_session_sections_v2.py").read_text()
    assert "def upgrade" in p and "def downgrade" in p and "column_exists" in p
