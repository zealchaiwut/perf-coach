"""#2221: one display name for a race-linked run; a session appears once in Your days."""
from tests.test_race_link_surfaces__2185 import *  # noqa: F401,F403  (seeded fixture + helpers)
from tests.test_race_link_surfaces__2185 import _build, SUN, UID
from sqlalchemy.orm import Session


def test_workout_display_name_helper():
    from types import SimpleNamespace as N
    from backend.services.revamp_home import workout_display_name

    w = N(name="Night Run")
    assert workout_display_name(w, N(name="Adda Half Marathon")) == {"name": "Adda Half Marathon", "subtitle": "Night Run"}
    assert workout_display_name(w) == {"name": "Night Run", "subtitle": None}


def test_review_queue_uses_helper(seeded):
    from backend.services.review_queue import review_queue

    e, ids = seeded
    with Session(e) as s:
        rows = review_queue(s, UID, SUN)
    it = next(r for r in rows if r["id"] == ids["long"])
    assert it["name_display"] == "Adda Half Marathon" and it["subtitle"] == "Night Run"


def test_session_appears_once_in_your_days(seeded):
    e, ids = seeded
    out = _build(e)
    seen = []
    for g in out["your_days"]["groups"]:
        if g["kind"] == "to_review":
            seen += [i["id"] for i in g["items"]]
        elif g["kind"] in ("today", "last_done"):
            seen += [i.get("workout_id") for i in g["items"] if i.get("workout_id")]
    assert len(seen) == len(set(seen))
    assert ids["long"] in seen
    tr = next(g for g in out["your_days"]["groups"] if g["kind"] == "to_review")
    assert all(i["date"] < SUN.isoformat() for i in tr["items"])
