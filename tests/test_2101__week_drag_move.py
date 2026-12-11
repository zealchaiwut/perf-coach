"""#2101 Drag a planned/draft session to another day; card menu. Mock: WeekClick (B)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BOARD = (ROOT / "frontend/js/v2-plan-week-board.js").read_text(encoding="utf-8")
DRAG = (ROOT / "frontend/js/v2-plan-week-drag.js").read_text(encoding="utf-8")
MENU = (ROOT / "frontend/js/v2-plan-week-card-menu.js").read_text(encoding="utf-8")
TOAST = (ROOT / "frontend/js/v2-toast.js").read_text(encoding="utf-8")
LOG = (ROOT / "frontend/js/v2-training-log.js").read_text(encoding="utf-8")
HTML = (ROOT / "frontend/pages/v2-training-plan.html").read_text(encoding="utf-8")
MAIN = (ROOT / "backend/main.py").read_text(encoding="utf-8")
NODE = shutil.which("node")


def test_scripts_loaded_on_page():
    for f in ("v2-toast.js", "v2-plan-week-drag.js", "v2-plan-week-card-menu.js"):
        assert "/js/" + f in HTML


def test_drag_states_and_touch():
    for s in ("wk-day--valid", "wk-day--refuse", "sc--moving", "touchstart", "touchmove", "dragstart"):
        assert s in DRAG
    assert "day total" in DRAG and "Drop on " in DRAG


def test_done_and_race_not_draggable():
    assert "draggable: state === 'planned' || state === 'draft' || state === 'missed'" in BOARD


def test_toast_8s_undo():
    assert "8000" in TOAST and "Moved ' + name + ' to '" in BOARD and "'Undo'" in BOARD


def test_menu_items_by_state():
    for s in ("Open", "Edit", "Move to…", "Duplicate", "Skip…", "Delete", "Keep", "Discard",
              "Change type and RPE", "Unlink from plan"):
        assert s in MENU
    assert "'m'" in MENU and "'M'" in MENU


def test_log_calendar_refreshes_without_reload():
    assert "plan:changed" in BOARD and "plan:changed" in LOG


def test_backend_endpoints_present():
    assert '/api/planned-sessions/{ps_id}/duplicate' in MAIN
    assert "_refuse_race_day" in MAIN


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_day_total_and_labels_in_node():
    js = (
        "global.window=global;" + DRAG +
        "const data={week_start:'2026-12-14',days:[{date:'2026-12-16',items:[{id:'a',name:'Sharpener 4 × 400 m',estimated_tss:32,status:'planned'}]},"
        "{date:'2026-12-18',items:[{id:'b',estimated_tss:15,status:'missed'}]},{date:'2026-12-20',items:[{kind:'race',estimated_tss:155}]}],drafts:[]};"
        "const D=window.V2PlanWeekDrag;"
        "console.log(JSON.stringify([D.fmtDay('2026-12-18'),D.dropLabel(data,'a','2026-12-18'),D.isRaceDay(data,'2026-12-20'),D.isRaceDay(data,'2026-12-18')]));"
    )
    out = subprocess.run([NODE, "-e", js], capture_output=True, text=True, check=True).stdout
    day, label, race, notrace = json.loads(out)
    assert day == "Fri 18 Dec"
    assert label == {"head": "Drop on Fri 18 Dec", "total": "day total 15 → 47 TSS"}
    assert race is True and notrace is False


def test_race_day_drop_refused_422_and_free_day_allowed():
    from datetime import date
    from uuid import uuid4

    from fastapi import HTTPException

    import backend.main as m

    class Q:
        def __init__(self, hit): self.hit = hit
        def filter(self, *a, **k): return self
        def first(self): return self.hit

    class S:
        def __init__(self, hit): self.hit = hit
        def query(self, *a): return Q(self.hit)

    with pytest.raises(HTTPException) as e:
        m._refuse_race_day(S((1,)), uuid4(), date(2026, 12, 20))
    assert e.value.status_code == 422
    assert m._refuse_race_day(S(None), uuid4(), date(2026, 12, 18)) is None


def test_coach_session_can_be_moved_but_not_edited():
    body = MAIN.split("def patch_planned_session")[1][:900]
    assert '{"confirm_warnings", "planned_date"}' in body
