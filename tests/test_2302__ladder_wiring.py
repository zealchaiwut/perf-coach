"""#2302 acceptance: step_rule wired into review confirm; threshold trigger; unique constraint."""
from datetime import date
from types import SimpleNamespace as N
from uuid import uuid4

from backend.models import UserLadderState
from backend.services import ladder_state as ls

UID = uuid4()
TODAY = date(2026, 12, 21)


class Q:
    def __init__(self, rows): self.rows = rows
    def filter(self, *a, **k): return self
    def order_by(self, *a, **k): return self
    def limit(self, *a, **k): return self
    def all(self): return list(self.rows)
    def first(self): return self.rows[0] if self.rows else None


class Sess:
    def __init__(self, planned=None, prev=None, earlier=(), state=(), plan=None):
        self.m = {"PlannedSession": [planned] if planned else [], "Workout": [], "TrainingPlan": [plan] if plan else [],
                  "UserLadderState": list(state)}
        self.prev, self.earlier, self.added, self.commits = prev, list(earlier), [], 0

    def query(self, *cols):
        c = cols[0]
        name = getattr(c, "__name__", None)
        if name:
            return Q(self.earlier if name == "Workout" else self.m[name])
        return Q([(self.prev,)] if self.prev else [])  # Workout.workout_date column query

    def add(self, row): self.added.append(row); self.m["UserLadderState"].append(row)
    def commit(self): self.commits += 1


def wk(execution, rpe=7, d=date(2026, 12, 20)):
    return N(id=uuid4(), user_id=UID, execution=execution, session_effort=rpe, workout_date=d)


def ex(**kw):
    return {"slot": "intervals", "step": "I3", "execution_pct": 90, "work_done_pct": 100,
            "faster_than_band": False, **kw}


def planned(): return N(short_reason=None)


def test_review_calls_step_rule_and_updates_ladder_auto():
    state = N(slot="intervals", step="I3", source="confirmed", updated_at=None)
    s = Sess(planned=planned(), prev=date(2026, 12, 17), state=[state])
    w = wk(ex())
    out = ls.on_session_reviewed(s, UID, w, TODAY)
    assert out["action"] == "up" and out["step"] == "I4"
    assert (state.step, state.source) == ("I4", "auto")
    assert w.execution["ladder_applied"] is True


def test_pain_steps_back_and_second_call_is_idempotent():
    state = N(slot="intervals", step="I3", source="confirmed", updated_at=None)
    p = N(short_reason="pain")
    s = Sess(planned=p, prev=date(2026, 12, 17), state=[state])
    w = wk(ex())
    assert ls.on_session_reviewed(s, UID, w, TODAY)["step"] == "I2"
    assert ls.on_session_reviewed(s, UID, w, TODAY) is None
    assert state.step == "I2"


def test_long_break_goes_two_back():
    state = N(slot="intervals", step="I4", source="confirmed", updated_at=None)
    s = Sess(planned=planned(), prev=date(2026, 12, 1), state=[state])
    assert ls.on_session_reviewed(s, UID, wk(ex(step="I4")), TODAY)["step"] == "I2"


def test_two_faster_in_a_row_raises_threshold_suggestion():
    p_rpe = ls.planned_rpe_for("intervals", "I3")
    earlier = [wk({"slot": "intervals", "faster_than_band": True, "rpe": p_rpe, "planned_rpe": p_rpe}, d=date(2026, 12, 17))]
    state = N(slot="intervals", step="I3", source="confirmed", updated_at=None)
    s = Sess(planned=planned(), prev=date(2026, 12, 17), earlier=earlier, state=[state])
    w = wk(ex(faster_than_band=True), rpe=p_rpe)
    out = ls.on_session_reviewed(s, UID, w, TODAY)
    assert out["threshold_suggestion"] is True
    s.earlier = [w]
    assert ls.threshold_suggestion_raised(s, UID, TODAY) is True


def test_no_suggestion_when_not_faster():
    s = Sess(planned=planned(), prev=date(2026, 12, 17))
    w = wk(ex())
    assert ls.on_session_reviewed(s, UID, w, TODAY)["threshold_suggestion"] is False
    s.earlier = [w]
    assert ls.threshold_suggestion_raised(s, UID, TODAY) is False


def test_unscored_workout_is_ignored():
    assert ls.on_session_reviewed(Sess(), UID, wk(None), TODAY) is None


def test_unique_constraint_user_slot():
    names = {c.name for c in UserLadderState.__table__.constraints}
    assert "uq_user_ladder_state_user_slot" in names
