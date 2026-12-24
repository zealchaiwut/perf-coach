"""#2099 one session card for the Week board, Log calendar and phone Week tab."""
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
READ = lambda p: (ROOT / p).read_text()
CARD = READ("frontend/js/lib/session-card.js")
BOARD = READ("frontend/js/v2-plan-week-board.js")
LOG = READ("frontend/js/v2-training-log.js")
CSS = READ("frontend/css/v3.css")
MOCK = READ("docs/revamp/mocks/v3/TrainingWeekStates.dc.html")

NODE = shutil.which("node")


def render(cards):
    script = (
        "global.window=global;global.AppCommon={escapeHtml:function(s){return String(s)}};require(%r);"
        "console.log(JSON.stringify(%s.map(c=>SessionCard.html(c))))"
    ) % (str(ROOT / "frontend/js/lib/session-card.js"), json.dumps(cards))
    out = subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


# Acceptance: every state in the board renders from real data -----------------
@pytest.mark.skipif(not NODE, reason="node not installed")
def test_every_state_renders():
    base = dict(kind="run", name="Evening Run", date="2026-12-10", durationMin=40, distanceKm=4.6, tss=36)
    states = ["done", "partial", "planned", "draft", "race", "missed", "skipped", "unplanned", "instead_of"]
    out = render([dict(base, state=s, percent=58, plannedId="p1", source="stryd") for s in states])
    assert len(out) == len(states)
    for s, h in zip(states, out):
        assert 'data-sc-state="%s"' % s in h
    done, partial, planned, draft, race, missed, skipped, *_ = out
    assert "40 min · 4.6 km · 36 TSS" in done and 'title="Synced from Stryd"' in done and "sc-src-i" in done  # #2134: icon only
    assert "58%" in partial and "progressbar" in partial
    assert "Keep" in draft and "Edit" in draft and "Discard draft" in draft
    assert "Log it" in missed and "Move" in missed and "Skip" in missed
    assert "Skipped" in skipped


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_notes_and_race_and_empty_day():
    h = render([dict(state="done", kind="quality_run", name="Afternoon Run", date="2026-12-10", planName="Intervals 6 × 800 m", movedFrom="Wed")])[0]
    assert "counts for Intervals 6 × 800 m · moved from Wed" in h
    h = render([dict(state="instead_of", kind="run", name="Run", date="2026-12-10", planName="Plyo")])[0]
    assert "instead of Plyo" in h
    h = render([dict(state="race", kind="race", name="Adda Half", date="2026-12-13", priority="C", source="season")])[0]
    assert "Race · C" in h and "from Season" in h
    assert "Rest day" not in CARD
    script = "global.window=global;global.AppCommon={escapeHtml:function(s){return String(s)}};require(%r);console.log(SessionCard.emptyDayHtml('2026-12-11'))" % str(ROOT / "frontend/js/lib/session-card.js")
    assert "Free day" in subprocess.run([NODE, "-e", script], capture_output=True, text=True).stdout


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_source_has_tooltip_and_cards_are_buttons():
    h = render([dict(state="planned", kind="strength", name="A", date="2026-12-10", source="coach", tss=30)])[0]
    assert h.startswith("<button") and 'title="Coach plan"' in h


def test_ghost_is_dashed_box():
    assert "sc--ghost" in CARD and ".sc--ghost{border:1px dashed" in CSS


# Acceptance: clicking any card opens the drawer --------------------------------
def test_all_surfaces_use_shared_card_and_bind_click():
    for src in (BOARD, LOG):  # #2364: the phone Home has its own read-only rows
        assert "SessionCard.html" in src and "SessionCard.bind" in src
    assert "V2SessionEditor.openPlanned" in CARD  # planned/draft/coach cards open the drawer
    assert "V2SessionDrawer" in CARD  # #2102: one drawer for done runs, strength and planned


def test_old_renderers_deleted():
    for gone in ("function sessionCard(", "function draftCard(", "function cardClass(", "bindCoachPopover"):
        assert gone not in BOARD
    for gone in ("function sessionCardClass(", "function whoChipHtml(", "function cardTypeLabel(", "rv-month-card rv-session"):
        assert gone not in LOG


def test_pages_load_card_script():
    for page in ("v2-training-plan", "v2-training-log", "m-shell"):
        assert "session-card.js" in READ("frontend/pages/%s.html" % page)


def test_no_text_under_11px():
    import re
    block = CSS[CSS.index("#2099 session card"):]
    assert not [s for s in re.findall(r"font-size:([\d.]+)px", block) if float(s) < 11]


# #2166 the race card never links to the removed /v2/season page ----------------
def test_race_card_url_never_uses_v2_season():
    assert "/v2/season" not in CARD
    h = render([dict(state="race", kind="race", name="Adda Half", date="2026-12-13", race_id="abc", priority="C", source="season")])[0]
    assert "/v2/season" not in h
