"""#2286 U-2: validate_edit per kind + accept path (stale, linked day swap, atomic). No DB/HTTP."""
import uuid
from datetime import date
from types import SimpleNamespace

import pytest

from backend.services import refinement_validation as rv
from backend.services import refine_week_draft as rw

WS = date(2027, 1, 18)
UID = uuid.uuid4()


def _row(i, d, slot, variant, ex=(), **kw):
    v2 = {"slot": slot, "variant": variant,
          "sections": [{"exercises": [{"name": n} for n in ex]}] if ex else []}
    return {"id": f"s{i}", "planned_date": date(2027, 1, d), "session_type": "run", "name": slot,
            "session_v2": v2, "status": "draft", "plan_source": "draft", **kw}


def rows():
    return [_row(1, 19, "threshold", "tempo"), _row(2, 21, "easy", "easy"),
            _row(3, 22, "strength", "A_lower", ("Calf raise",)), _row(4, 24, "long", "long_easy")]


def st(r=None, **kw):
    s = rv.build_week_state(WS, r or rows(), {"hard_days_apart_hours": 48}, **kw)
    return s


def ok(e, **kw):
    assert rv.validate_edit({"reason": "r", **e}, st(**kw)) is None


def bad(e, frag="", **kw):
    err = rv.validate_edit({"reason": "r", **e}, st(**kw))
    assert err and frag in err
    return err


def test_pick_valid_and_invalid():
    ok({"kind": "pick", "slot_ref": "s1", "option_id": _alt()})
    bad({"kind": "pick", "slot_ref": "s1", "option_id": "threshold:made_up"}, "offered")


def _alt():
    from backend.services import draft_options as do
    return next(o["id"] for o in do.build_options(rows())["slots"]["s1"] if not o["current"])


def test_day_swap_valid_and_invalid():
    ok({"kind": "day_swap", "a": "2027-01-21", "b": "2027-01-22"})
    bad({"kind": "day_swap", "a": "2027-01-19", "b": "2027-01-23"}, "swap")  # quality day before long


def test_day_swap_blocked_day():
    bad({"kind": "day_swap", "a": "2027-01-21", "b": "2027-01-22"}, "swap", blocked={date(2027, 1, 22)})


def test_day_swap_plyo_before_quality():
    r = [_row(1, 20, "threshold", "tempo"), _row(2, 21, "plyo", "P1"), _row(3, 24, "long", "long_easy")]
    after = [_row(1, 20, "threshold", "tempo"), _row(2, 19, "plyo", "P1")]
    assert rv._plyo_before_quality(after) and not rv._plyo_before_quality(r)


def test_kept_session_never_changed():
    r = rows()
    r[1]["plan_source"] = "mine"
    r[1]["status"] = "planned"
    err = rv.validate_edit({"kind": "day_swap", "a": "2027-01-21", "b": "2027-01-22", "reason": "r"}, st(r))
    assert err


def test_exercise_swap_valid_and_invalid():
    ok({"kind": "exercise_swap", "session_ref": "s3", "from": "Calf raise", "to": "Hip thrust"})
    bad({"kind": "exercise_swap", "session_ref": "s3", "from": "Calf raise", "to": "Snatch"}, "swap list")
    s = rv.build_week_state(WS, rows(), {"equipment": ["none"]})
    assert rv.validate_edit({"kind": "exercise_swap", "session_ref": "s3", "from": "Calf raise",
                             "to": "Hip thrust", "reason": "r"}, s)  # bench not available


def test_constraint_valid_and_invalid():
    ok({"kind": "constraint", "type": "max_minutes", "day": "2027-01-20", "value": "45"})
    bad({"kind": "constraint", "type": "max_minutes", "day": "2027-01-20", "value": "5"}, "10-240")
    bad({"kind": "constraint", "type": "teleport", "day": "2027-01-20", "value": "x"}, "fixed list")


def test_whole_week_tss_band_hours_and_intensity():
    r = rows()
    for x in r:
        x.update(minutes=60, tss=50, run_subtype="easy")
    s = st(r, target_tss=200)
    assert rv.check_week(r, s) is None
    assert "band" in rv.check_week(r, st(r, target_tss=400))
    s2 = rv.build_week_state(WS, r, {"hours_available": 3}, target_tss=None)
    assert "available" in rv.check_week(r, s2)
    s3 = st(r, intensity_target={"z1": 80, "z2": 10, "z3": 10})
    for x in r:
        x["run_subtype"] = "threshold"
    assert "guardrail" in rv.check_week(r, s3)


def test_pick_rejected_when_week_leaves_band():
    r = rows()
    for x in r:
        x.update(minutes=60, tss=50)
    alt = _alt()
    r[0]["option_effects"] = {alt: {"tss": 150}}
    err = rv.validate_edit({"kind": "pick", "slot_ref": "s1", "option_id": alt, "reason": "r"},
                           st(r, target_tss=200))
    assert err and "band" in err


# ---- accept ------------------------------------------------------------------------------

class FakeDB:
    def __init__(self, prop):
        self.prop, self.commits, self.rollbacks = prop, 0, 0

    def get(self, model, pid):
        return self.prop

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def _orm(rs):
    return [SimpleNamespace(id=r["id"], planned_date=r["planned_date"], session_type="run", name=r["name"],
                            session_v2=r["session_v2"], structure=None, status="draft", plan_source="draft",
                            updated_at=None) for r in rs]


def _setup(items):
    orm = _orm(rows())
    h = rw.base_hash([rv._dict(r) for r in orm])
    prop = SimpleNamespace(id=uuid.uuid4(), user_id=UID, week_start=WS, base_hash=h, status="ready")
    kw = dict(rows_fn=lambda db, u, w: orm, items_fn=lambda db, p: items,
              state_fn=lambda db, u, w, rs: rv.build_week_state(w, rs, {}), invalidate=lambda u: inv.append(u))
    inv = []
    return prop, orm, kw, inv


def _it(kind, group=None, **kw):
    return SimpleNamespace(id=uuid.uuid4(), group_id=group, kind=kind, valid=True, decision="pending",
                           decided_at=None, reason="r", session_refs=kw.get("refs", []),
                           before=kw.get("before"), after=kw.get("after"))


def test_stale_proposal_cannot_be_applied():
    it = _it("day_swap", "g", before={"a": "2027-01-21", "b": "2027-01-22"})
    prop, orm, kw, inv = _setup([it])
    orm[0].name = "edited by hand"  # week changed after the proposal
    db = FakeDB(prop)
    with pytest.raises(rv.ProposalStale):
        rv.accept_proposal(db, UID, prop.id, **kw)
    assert prop.status == "stale" and it.decision == "pending" and inv == []
    assert [r.planned_date.day for r in orm] == [19, 21, 22, 24]


def test_day_swap_moves_both_sessions_in_one_transaction():
    it = _it("day_swap", "g", before={"a": "2027-01-21", "b": "2027-01-22"})
    prop, orm, kw, inv = _setup([it])
    db = FakeDB(prop)
    out = rv.accept_proposal(db, UID, prop.id, **kw)
    assert out["status"] == "applied" and db.commits == 1
    days = {r.id: r.planned_date.day for r in orm}
    assert days["s2"] == 22 and days["s3"] == 21
    assert it.decision == "accepted" and inv == [UID]


def test_two_session_swap_moves_both():
    it = _it("day_swap", "g", before={"a": "2027-01-21", "b": "2027-01-22"})
    prop, orm, kw, _ = _setup([it])
    # strength is a draft too; swapping Thu easy <-> Fri strength moves both
    db = FakeDB(prop)
    rv.accept_proposal(db, UID, prop.id, **kw)
    days = {r.id: r.planned_date.day for r in orm}
    assert days["s2"] == 22 and days["s3"] == 21 and db.commits == 1


def test_invalid_group_is_skipped_whole():
    it = _it("day_swap", "g", before={"a": "2027-01-19", "b": "2027-01-23"})  # quality before long
    prop, orm, kw, inv = _setup([it])
    out = rv.accept_proposal(FakeDB(prop), UID, prop.id, **kw)
    assert out["applied"] == [] and out["rejected"] and inv == []
    assert [r.planned_date.day for r in orm] == [19, 21, 22, 24]


def test_write_failure_rolls_back_without_commit(monkeypatch):
    it = _it("day_swap", "g", before={"a": "2027-01-21", "b": "2027-01-22"})
    prop, orm, kw, inv = _setup([it])
    monkeypatch.setattr(rv, "_write", lambda e, o: (_ for _ in ()).throw(RuntimeError("boom")))
    db = FakeDB(prop)
    with pytest.raises(RuntimeError):
        rv.accept_proposal(db, UID, prop.id, **kw)
    assert db.commits == 0 and db.rollbacks == 1 and inv == []


def test_pick_and_exercise_swap_accept():
    alt = _alt()
    p1 = _it("pick", refs=["s1"], after={"option_id": alt})
    p2 = _it("exercise_swap", refs=["s3"], before={"exercise": "Calf raise"}, after={"exercise": "Hip thrust"})
    prop, orm, kw, _ = _setup([p1, p2])
    rv.accept_proposal(FakeDB(prop), UID, prop.id, **kw)
    assert orm[0].session_v2["variant"] == alt.split(":")[1] and orm[0].structure is orm[0].session_v2
    assert orm[2].session_v2["sections"][0]["exercises"][0]["name"] == "Hip thrust"
