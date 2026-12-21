"""#2285 U-1: refine_week_draft with a stubbed LLM. No DB, no HTTP."""
import time
import uuid
from datetime import date
from types import SimpleNamespace

import pytest

from backend.services import draft_options as do
from backend.services import refine_week_draft as rw

WS = date(2027, 1, 18)  # Monday
UID = uuid.uuid4()


def _row(i, d, slot, variant, exercises=()):
    v2 = {"slot": slot, "variant": variant,
          "sections": [{"exercises": [{"name": n} for n in exercises]}] if exercises else []}
    return {"id": f"s{i}", "planned_date": date(2027, 1, d), "session_type": "run", "name": slot,
            "session_v2": v2, "status": "draft"}


ROWS = [
    _row(1, 19, "threshold", "tempo"),
    _row(2, 21, "easy", "easy"),
    _row(3, 22, "strength", "A_lower", ("Calf raise",)),
    _row(4, 24, "long", "long_easy"),
]
OPTS = do.build_options(ROWS)
CTX = {"week_start": "2027-01-18"}


class FakeDB:
    def __init__(self, prop):
        self.prop, self.added = prop, []
        self.commits = 0

    def get(self, model, pid):
        return self.prop

    def add(self, o):
        self.added.append(o)

    def commit(self):
        self.commits += 1


def _prop():
    return SimpleNamespace(id=uuid.uuid4(), user_id=UID, week_start=WS, status="pending", error=None,
                           latency_ms=None, finished_at=None, model=None, tokens_in=None, tokens_out=None)


@pytest.fixture
def wired(monkeypatch):
    monkeypatch.setattr(rw, "_prep", lambda db, uid, ws: (WS, {"ai_refine_enabled": True}, ROWS, CTX, OPTS))
    monkeypatch.setattr(rw, "_enabled", lambda s: True)


def _good_pick():
    opt = OPTS["slots"]["s1"][1]["id"]
    return {"kind": "pick", "slot_ref": "s1", "option_id": opt, "reason": "last 2 threshold cut short"}


def test_valid_response_saves_ready_proposal(wired):
    def call(ctx, opts, usage):
        usage.update(model="m-fast", tokens_in=900, tokens_out=120)
        return {"edits": [_good_pick(), {"kind": "day_swap", "a": "2027-01-21", "b": "2027-01-20", "reason": "busy Thu"}]}
    p = _prop()
    db = FakeDB(p)
    assert rw.run_refinement(db, p.id, call=call) == "ready"
    assert (p.model, p.tokens_in, p.tokens_out) == ("m-fast", 900, 120)
    assert p.latency_ms is not None and p.finished_at is not None
    pick = next(i for i in db.added if i.kind == "pick")
    assert pick.valid and pick.before["option_id"] == "threshold:tempo" and pick.decision != "x"


def test_invalid_edits_kept_with_reason(wired):
    bad = [
        {"kind": "pick", "slot_ref": "s1", "option_id": "threshold:made_up", "reason": "x"},
        {"kind": "flag", "area": "elbow", "severity": "real", "source": "notes", "reason": "x"},
        {"kind": "exercise_swap", "session_ref": "s3", "from": "Calf raise", "to": "Snatch", "reason": "x"},
        {"kind": "day_swap", "a": "2027-01-23", "b": "2027-01-24", "reason": "x"},  # quality day before long? long moves
        {"kind": "constraint", "type": "max_minutes", "day": "2027-02-20", "value": "30", "reason": "x"},
        {"kind": "pick", "slot_ref": "s1", "option_id": OPTS["slots"]["s1"][1]["id"], "reason": "r" * 61},
    ]
    p = _prop()
    db = FakeDB(p)
    assert rw.run_refinement(db, p.id, call=lambda c, o, u: {"edits": bad + [_good_pick()]}) == "ready"
    invalid = [i for i in db.added if not i.valid]
    assert len(invalid) >= 5 and all(i.invalid_reason for i in invalid)
    assert [i for i in db.added if i.valid and i.kind == "pick"]


def test_timeout_sets_failed_and_keeps_python(wired):
    p = _prop()
    db = FakeDB(p)
    assert rw.run_refinement(db, p.id, call=lambda c, o, u: time.sleep(0.5), timeout=0.05) == "failed"
    assert "timeout" in p.error and db.added == []


def test_bad_json_sets_failed(wired):
    p = _prop()
    db = FakeDB(p)
    assert rw.run_refinement(db, p.id, call=lambda c, o, u: None) == "failed"
    assert p.error


class _Q:
    def __init__(self, first=None, scalar=0):
        self._first, self._scalar = first, scalar

    def filter(self, *a, **k):
        return self

    def order_by(self, *a, **k):
        return self

    def first(self):
        return self._first

    def scalar(self):
        return self._scalar


class ReqDB:
    def __init__(self, cached=None, count=0):
        self.cached, self.count, self.added, self.queries = cached, count, [], 0

    def query(self, what):
        self.queries += 1
        return _Q(first=self.cached, scalar=self.count) if self.queries == 1 else _Q(scalar=self.count)

    def add(self, o):
        o.id = uuid.uuid4()
        self.added.append(o)

    def flush(self):
        pass

    def commit(self):
        pass


def test_cache_hit_returns_existing_proposal_without_enqueue(wired):
    cached = SimpleNamespace(id=uuid.uuid4(), status="ready")
    jobs = []
    out = rw.request_refinement(ReqDB(cached=cached), UID, WS, enqueue=lambda *a, **k: jobs.append(a))
    assert out == {"proposal_id": str(cached.id), "status": "ready", "cached": True}
    assert jobs == []


def test_limit_of_four_per_week(wired):
    with pytest.raises(rw.RefineLimit) as e:
        rw.request_refinement(ReqDB(count=4), UID, WS, enqueue=lambda *a, **k: None)
    assert e.value.count == 4


def test_new_request_enqueues_job(wired):
    jobs = []
    db = ReqDB(count=1)
    out = rw.request_refinement(db, UID, WS, enqueue=lambda *a, **k: jobs.append((a, k)))
    assert out["status"] == "pending" and jobs[0][0][0] == "refine_week_draft"
    assert db.added[0].base_hash and db.added[0].input_hash


def test_disabled_skips(monkeypatch):
    monkeypatch.setattr(rw, "_prep", lambda db, uid, ws: (WS, {"ai_refine_enabled": False}, ROWS, CTX, OPTS))
    with pytest.raises(rw.RefineDisabled):
        rw.request_refinement(ReqDB(), UID, WS, enqueue=lambda *a, **k: None)


def test_options_offer_2_to_3_variants_and_valid_moves():
    assert all(2 <= len(v) <= 3 for v in OPTS["slots"].values())
    # Thu->Fri... threshold Tue/long Sat: moving threshold to Fri (the day before long) is not allowed
    assert {"a": "2027-01-19", "b": "2027-01-23"} not in OPTS["day_moves"]


def test_worker_dispatches_job():
    from backend import worker_app
    assert "refine_week_draft" in worker_app._DISPATCH
