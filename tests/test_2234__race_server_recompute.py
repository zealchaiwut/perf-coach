"""#2234 — server owns load-plan recompute + cache drop on race writes; repair script; consistency check.

No live HTTP and no real DB: services are exercised through their seams.
"""
import importlib.util
import os
import uuid
from datetime import date
from types import SimpleNamespace

from backend.services import race_calibration as rc
from backend.services import race_sync

UID = uuid.uuid4()


class _FakeQuery:
    def __init__(self, db, model):
        self.db, self.model = db, model

    def filter(self, *a, **k):
        return self

    def delete(self, **k):
        self.db.ops.append(("delete", self.model.__name__))
        return 1

    def update(self, vals, **k):
        self.db.ops.append(("update", self.model.__name__, {c.key: v for c, v in vals.items()}))
        return 1


class _FakeDB:
    def __init__(self):
        self.ops, self.commits, self.rollbacks = [], 0, 0

    def query(self, model):
        return _FakeQuery(self, model)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


# AC1 + AC2: any race write re-applies the plan (no draft/persist) and drops caches after it.
def test_after_race_write_reapplies_plan_then_drops_caches(monkeypatch):
    calls = []
    monkeypatch.setattr(rc, "record_todays_predictions", lambda *a, **k: None)
    monkeypatch.setattr(rc, "ensure_prediction_history", lambda *a, **k: None)
    monkeypatch.setattr("backend.services.data_version.bump_data_version", lambda *a, **k: 1)
    monkeypatch.setattr(
        "backend.services.v3_load_plan.apply_load_plan",
        lambda db, uid, **kw: calls.append(("apply", uid, kw)),
    )
    monkeypatch.setattr(race_sync, "drop_race_caches", lambda uid: calls.append(("drop", uid)))
    db = _FakeDB()
    rc.after_race_write(db, UID)
    assert calls == [
        ("apply", UID, {"draft_settings": None, "persist_settings": False}),
        ("drop", UID),
    ]


def test_caches_still_dropped_when_plan_rebuild_fails(monkeypatch):
    calls = []
    monkeypatch.setattr(rc, "record_todays_predictions", lambda *a, **k: None)
    monkeypatch.setattr(rc, "ensure_prediction_history", lambda *a, **k: None)
    monkeypatch.setattr("backend.services.data_version.bump_data_version", lambda *a, **k: 1)

    def boom(*a, **k):
        raise RuntimeError("plan down")

    monkeypatch.setattr("backend.services.v3_load_plan.apply_load_plan", boom)
    monkeypatch.setattr(race_sync, "drop_race_caches", lambda uid: calls.append(uid))
    db = _FakeDB()
    rc.after_race_write(db, UID)
    assert calls == [UID] and db.rollbacks >= 1


def test_drop_race_caches_drops_snapshots_and_derived_rows(monkeypatch):
    from backend.services import home_cache

    seen = []
    monkeypatch.setattr(home_cache, "invalidate", lambda uid: seen.append(("inv", uid)))
    monkeypatch.setattr(home_cache, "snapshot_drop", lambda uid: seen.append(("snap", uid)))

    class _S:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def query(self, model):
            return _FakeQuery(self, model)

        ops = []

        def commit(self):
            seen.append(("commit",))

    import sqlalchemy.orm as orm

    monkeypatch.setattr(orm, "Session", lambda engine: _S())
    race_sync.drop_race_caches(UID)
    assert ("inv", UID) in seen and ("snap", UID) in seen and ("commit",) in seen
    assert race_sync.RACE_DERIVED_PREFIXES == (
        "derived:race_list:", "derived:projection:", "derived:race_estimate:",
    )


# AC3: delete removes dependents and clears a_race_id.
def test_delete_race_dependents_removes_rows_and_clears_a_race():
    db = _FakeDB()
    rid = uuid.uuid4()
    race_sync.delete_race_dependents(db, UID, rid)
    assert ("delete", "RacePrediction") in db.ops
    assert ("delete", "RaceCheckpoint") in db.ops
    assert ("delete", "RaceCalibration") in db.ops
    assert ("update", "RevampLoadSettings", {"a_race_id": None}) in db.ops


# AC5: consistency check flags mismatch, ignores matches.
class _Row(SimpleNamespace):
    pass


class _MismatchDB:
    def __init__(self, rows):
        self.rows = rows

    def query(self, model):
        rows = self.rows

        class Q:
            def filter(self, *a):
                return self

            def all(self):
                return rows

        return Q()


def test_plan_mismatches_flags_stale_race_tss(monkeypatch):
    wk = date(2027, 1, 4)
    monkeypatch.setattr(
        "backend.services.v3_load_plan.plan_from_user",
        lambda db, uid, **k: {"weeks": [{"week_start": wk, "race_tss": 120, "target_tss": 400}]},
    )
    stale = _Row(week_start=wk, race_tss=720.0, target_tss=1000.0)
    mm = race_sync.plan_mismatches(_MismatchDB([stale]), UID)
    assert mm == [{"week_start": wk, "race_tss": (720.0, 120.0), "target_tss": (1000.0, 400.0)}]
    ok = _Row(week_start=wk, race_tss=120.0, target_tss=400.0)
    assert race_sync.plan_mismatches(_MismatchDB([ok]), UID) == []


# AC4: repair script is dry-run by default and writes nothing; --apply fixes + drops caches.
def _load_script():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "recompute_load_plan.py")
    spec = importlib.util.spec_from_file_location("recompute_load_plan", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _wire_script(monkeypatch, mod):
    state = {"race": 720.0, "dropped": False}
    wk = date(2027, 1, 4)
    monkeypatch.setattr(mod, "_snapshot", lambda db, uid: {wk: (state["race"], state["race"] + 280)})

    def fake_recompute(db, uid):
        state["race"] = 120.0  # the "write"

    monkeypatch.setattr(race_sync, "recompute_load_plan", fake_recompute)
    monkeypatch.setattr(race_sync, "drop_race_caches", lambda uid: state.__setitem__("dropped", True))
    return state, wk


def test_repair_script_dry_run_reports_and_rolls_back(monkeypatch):
    mod = _load_script()
    state, wk = _wire_script(monkeypatch, mod)
    db = _FakeDB()
    changes = mod.recompute_user(db, UID)  # default = dry run
    assert changes[0]["race_tss"] == (720.0, 120.0)
    assert db.rollbacks == 1 and db.commits == 0 and state["dropped"] is False


def test_repair_script_apply_commits_and_drops_caches(monkeypatch):
    mod = _load_script()
    state, wk = _wire_script(monkeypatch, mod)
    db = _FakeDB()
    mod.recompute_user(db, UID, dry_run=False)
    assert db.commits == 1 and db.rollbacks == 0 and state["dropped"] is True


def test_repair_script_cli_defaults_to_dry_run(monkeypatch, capsys):
    import sqlalchemy.orm as orm

    mod = _load_script()
    seen = []
    monkeypatch.setattr(mod, "recompute_user", lambda db, uid, dry_run=True: seen.append(dry_run) or [])

    class _S:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(orm, "Session", lambda engine: _S())
    assert mod.main(["--user-id", str(UID)]) == 0
    assert mod.main(["--user-id", str(UID), "--dry-run"]) == 0
    assert mod.main(["--user-id", str(UID), "--apply"]) == 0
    assert seen == [True, True, False]
