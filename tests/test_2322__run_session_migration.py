"""#2322 migration test on a copy of existing drafts: runs go lean, strength and done workouts stay."""
import copy
import pathlib
import uuid
from datetime import date
from types import SimpleNamespace

from backend.services import run_derive as rd

LEGACY_RUN = {"schema_version": 2, "kind": "run", "slot": "threshold", "variant": "tempo", "sections": [
    {"type": "warmup", "name": "Warm-up", "params": {"minutes": 15, "pace_target": "8:00", "power_target": 200,
                                                    "distance_km": 1.9},
     "target": {"zone": "easy", "km": 1.9, "pace_text": "7:30–8:20/km"}},
    {"type": "run_main", "name": "20 min tempo", "params": {"minutes": 20, "pace_target": "6:20",
                                                           "power_target": 282, "distance_km": 3.1},
     "target": {"zone": "tempo", "km": 3.1, "pace_text": "6:00–6:40/km", "power_text": "267–297 W"}},
    {"type": "interval", "name": "8 × 2 min", "params": {"rounds": 8, "work_s": 120, "rest_s": 60, "minutes": 21},
     "target": {"zone": "vo2"}},
    {"type": "cooldown", "name": "Cool-down", "params": {"minutes": 10}, "target": {"zone": "easy"}},
]}
STRENGTH = {"schema_version": 2, "kind": "strength",
            "sections": [{"type": "straight", "name": "Squat", "params": {"rest_s": 90}, "exercises": []}]}


def row(v2, structure=None, typ="run"):
    return SimpleNamespace(id=uuid.uuid4(), user_id=1, planned_date=date(2026, 12, 23), session_type=typ,
                           name="n", session_v2=v2, structure=structure if structure is not None else v2)


class FakeDb:
    def __init__(self, rows):
        self.rows = rows

    def query(self, model):
        outer = self

        class Q:
            def order_by(self, *_):
                return outer.rows

            def filter(self, *_):
                return self

            def first(self):
                return SimpleNamespace(threshold_pace_seconds_per_km=360)
        return Q()

    def flush(self):
        pass

    def rollback(self):
        pass


def test_existing_drafts_are_rewritten_lean_and_strength_untouched():
    rows = [row(copy.deepcopy(LEGACY_RUN)), row(copy.deepcopy(STRENGTH), typ="strength")]
    before_strength = copy.deepcopy(rows[1].session_v2)
    rep = rd.rewrite_planned_runs(FakeDb(rows))
    assert rep["rewritten"] == 1
    secs = rows[0].session_v2["sections"]
    assert [s["kind"] for s in secs] == ["warmup", "main", "reps", "cooldown"]
    assert [s["zone"] for s in secs] == ["easy", "tempo", "hard", "easy"]
    for s in secs:
        assert "target" not in s and not {"pace_target", "power_target"} & set(s["params"])
    assert secs[1]["params"] == {"minutes": 20}
    assert secs[2]["params"] == {"rounds": 8, "work_s": 120, "rest_s": 60} and secs[2]["recovery_kind"] == "jog"
    assert rows[0].structure["sections"] == secs  # mirrored structure is lean too
    assert rows[1].session_v2 == before_strength


def test_migration_is_idempotent_and_derived_values_match_after():
    row0 = row(copy.deepcopy(LEGACY_RUN))
    rd.rewrite_planned_runs(FakeDb([row0]))
    snap = copy.deepcopy(row0.session_v2)
    assert rd.rewrite_planned_runs(FakeDb([row0]))["rewritten"] == 0 and row0.session_v2 == snap
    from backend.services import athlete_profile as ap
    c = {"thresholds": {"cp": {"value": 297}, "threshold_pace": {"value": 360}}, "zones": ap.build_zones(297, 360)}
    d = rd.derive_session(row0.session_v2, c)["sections"][1]
    assert d["pace_text"] == "6:00–6:40/km" and d["power_text"] == "267–297 W"  # same words the legacy block stored


def test_migration_file_is_new_random_id_with_guard_and_downgrade():
    p = pathlib.Path("alembic/versions/2a5dac0fac8e_lean_run_sessions.py").read_text()
    assert "def upgrade" in p and "def downgrade" in p and "column_exists" in p and "rewrite_planned_runs" in p
