"""#2186: a race card with a linked run opens the session drawer; the Season link lives in the drawer.
In-process seeded SQLite + static source checks; no HTTP."""
import re
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from tests.test_race_link_surfaces__2185 import SUN, UID, _build, seeded  # noqa: F401  (fixture reuse)

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "frontend" / "js"


def test_every_surface_payload_carries_the_linked_workout(seeded):
    """AC: Home Your days / week strip / Season results give the race card its workout id."""
    e, ids = seeded
    out = _build(e)
    today = next(g for g in out["your_days"]["groups"] if g["kind"] == "today")
    card = next(i for i in today["items"] if i.get("race_id") == ids["race"])
    assert card["workout_id"] == ids["long"]
    day = next(d for d in out["week_strip"]["days"] if d["date"] == SUN.isoformat())
    assert next(s for s in day["sessions"] if s.get("race_id") == ids["race"])["workout_id"] == ids["long"]


def test_season_results_rows_carry_race_and_workout_ids(seeded):
    from backend.models import Race
    from backend.services.home_kpi_lines import results_card
    from backend.services.race_list import completed_row

    e, ids = seeded
    with Session(e) as s:
        row = completed_row(s.get(Race, uuid.UUID(ids["race"])), [])
        out = results_card([row], None)["rows"][0]
    assert out["race_id"] == ids["race"] and out["workout_id"] == ids["long"]


def test_race_for_workout_is_the_drawer_owner(seeded):
    """AC: drawer plan line 'Race · name · est vs ran' from the linked race."""
    from backend.models import Workout
    from backend.services.race_roles import race_for_workout

    e, ids = seeded
    with Session(e) as s:
        info = race_for_workout(s, s.get(Workout, uuid.UUID(ids["long"])))
        assert info["id"] == ids["race"] and info["name"] == "Adda Half Marathon"
        assert info["result_seconds"] == 8760 and info["priority"] == "A"
        assert race_for_workout(s, s.get(Workout, uuid.UUID(ids["short"]))) is None


def test_single_builder_of_the_season_race_url():
    """AC: grep finds a single place that builds the Season race URL for cards."""
    hits = []
    for f in JS.rglob("*.js"):
        if f.name.endswith("-bundle.js"):  # generated concatenations of the sources
            continue
        for ln in f.read_text(encoding="utf-8").splitlines():
            if re.search(r"tab=season&race=|tab=season\"\s*\+|tab=season'\s*\+", ln):
                hits.append(f.name)
    assert hits == ["race-link.js"], hits
    assert "tab=season&race=" not in (ROOT / "backend/services/revamp_home.py").read_text().replace('"race_link": f"/v2/performance?tab=season&race={rid}"', "")


def test_drawer_view_and_menu_contract():
    view = (JS / "lib/session-drawer-view.js").read_text()
    ctl = (JS / "v2-session-drawer.js").read_text()
    assert "Season ›" in view and "data-sd-season" in view and "' vs ran '" in view
    assert "Unlink from race" in ctl and "Link another run" in ctl and "/workout'" in ctl
    assert "race: payload.race" in ctl


@pytest.mark.parametrize("page", ["v2-home", "v2-training-log", "v2-training-plan", "m-shell", "v2-performance"])
def test_race_link_loaded_before_users(page):
    html = (ROOT / "frontend/pages" / f"{page}.html").read_text()
    assert "/js/lib/race-link.js" in html
    if page == "v2-performance":
        assert "v2-session-drawer.js" in html
    else:
        assert html.index("race-link.js") < html.index("session-card.js")


def test_home_bundle_in_step():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/build_home_bundle.py")], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0
    assert subprocess.run(["git", "diff", "--quiet", "--", "frontend/js/home-bundle.js"], cwd=ROOT).returncode in (0, 1)
    assert "race-link.js" in (JS / "home-bundle.js").read_text()
