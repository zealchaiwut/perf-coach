"""#2335 guided draft: defaults == quick draft, the options are followed, and Step 3 (preview) is what is created."""
import uuid
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.auth import resolve_user
from backend.main import app
from backend.models import PlannedSession, User
from backend.routers import v3_season
from backend.services import week_draft as wd
from tests._sqlite_seed__2128 import make_engine

UID = uuid.uuid4()
WK = "2030-01-07"


@pytest.fixture()
def env(monkeypatch):
    eng = make_engine()
    with Session(eng) as db:
        db.add(User(id=UID, name="t2335", is_active=True))
        db.commit()
    monkeypatch.setattr(v3_season, "engine", eng)
    monkeypatch.setattr(wd, "week_from_applied", lambda *a, **k: {"phase": "build", "training_tss": 400, "target_tss": 400})
    monkeypatch.setattr(wd, "plan_from_user", lambda *a, **k: {"weeks": []})
    app.dependency_overrides[resolve_user] = lambda: SimpleNamespace(id=UID, is_active=True, is_admin=False)
    yield TestClient(app), eng
    app.dependency_overrides.pop(resolve_user, None)


def _created(eng):
    with Session(eng) as db:
        return sorted((r.planned_date.isoformat(), r.session_type, r.name) for r in db.query(PlannedSession).all())


def _sessions(body):
    return sorted((str(s["planned_date"])[:10], s["session_type"], s["name"]) for s in body["sessions"])


def test_accepting_all_defaults_creates_the_quick_draft_week(env):
    """AC: Next, Next, Create draft (the defaults endpoint's answers) gives the same week as Quick draft."""
    c, eng = env
    d = c.get("/api/week-draft/defaults", params={"week": WK}).json()
    assert len(d["days"]) == 7 and d["run_count"] and d["long"]["suggested"]  # the dialog is filled from these
    opts = {}  # the dialog sends only what the athlete changed; accepting every default changes nothing
    quick = c.post("/api/week-draft/preview", json={"week": WK}).json()
    guided = c.post("/api/week-draft/preview", json={"week": WK, "options": opts}).json()
    assert _sessions(guided) == _sessions(quick)
    c.post("/api/week-draft", json={"week": WK, "options": opts})
    assert _created(eng) == _sessions(quick)


def test_four_runs_friday_blocked_r1_first_90_min_long_all_followed_and_step3_is_created(env):
    """AC: four runs, Friday Can't train, R1 first, 90 min long run: the week follows all four; Step 3 == created."""
    c, eng = env
    days = ["run", "run", "run", "rest", "none", "run", "long"]
    opts = {"days": days, "run_count": 4, "quality": ["race_pace"], "long_minutes": 90}
    prev = c.post("/api/week-draft/preview", json={"week": WK, "options": opts})
    assert prev.status_code == 200, prev.text
    body = prev.json()
    runs = [s for s in body["sessions"] if s["session_type"] == "run"]
    assert len(runs) == 4
    assert not any(str(s["planned_date"])[:10] == "2030-01-11" and s["session_type"] != "rest" for s in body["sessions"])  # Friday
    long_s = next(s for s in runs if s["structure"].get("run_subtype") == "longrun")
    assert long_s["structure"]["duration_minutes"] == 90
    q = [s for s in runs if (s["structure"] or {}).get("slot") == "race_pace"]
    assert q and str(q[0]["planned_date"])[:10] == "2030-01-07"  # race pace first (Mon, first open day)
    c.post("/api/week-draft", json={"week": WK, "options": opts})
    assert _created(eng) == _sessions(body)


def test_preview_carries_totals_checks_and_kept_so_the_review_computes_nothing_in_js(env):
    c, _ = env
    b = c.post("/api/week-draft/preview", json={"week": WK}).json()
    t = b["totals"]
    assert t["run_count"] == len([s for s in b["sessions"] if s["session_type"] == "run"])
    assert t["run_km"] > 0 and t["minutes"] > 0 and t["duration_label"].endswith(f"{t['minutes'] % 60:02d}")
    assert {c_["key"] for c_ in b["checks"]} == {"hard_days", "long_share"}
    assert all(isinstance(c_["ok"], bool) and c_["text"] for c_ in b["checks"])
    assert b["kept_sessions"] == []
