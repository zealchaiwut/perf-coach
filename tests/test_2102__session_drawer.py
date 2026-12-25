"""#2102 one session drawer for Week and Log (planned / done run / done strength)."""
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
READ = lambda p: (ROOT / p).read_text()
NODE = shutil.which("node")
VIEW = "frontend/js/lib/session-drawer-view.js"
CTRL = READ("frontend/js/v2-session-drawer.js")
CSS = READ("frontend/css/session-drawer.css")
MOCK = READ("docs/revamp/mocks/v3/SessionDrawer.dc.html")
LOG_HTML = READ("frontend/pages/v2-training-log.html")
PLAN_HTML = READ("frontend/pages/v2-training-plan.html")


def call(expr):
    script = (
        "global.window=global;global.AppCommon={escapeHtml:function(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;')}};"
        "require(%r);console.log(JSON.stringify(%s))" % (str(ROOT / VIEW), expr)
    )
    out = subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


PLANNED = dict(typeLabel="Intervals", sourceLabel="Planned · Coach", name="Sharpener 4 × 400 m", date="2026-12-16",
               dayLabel="Wed 16", durationMin=40, tss=32, coachNote="Keep it crisp.",
               sections=[dict(badge="RUN", name="Warm-up", sub="15 min easy + 4 strides")], editable=True)
RUN = dict(workoutId="w1", typeLabel="RUN", subLabel="INTERVAL", source="Strava", name="Afternoon Run", date="2026-12-10", startTime="14:57",
           distanceKm=7.15, durationSec=3735, paceSec=476, planName="Intervals 6 × 2 min", movedFrom="Wed 9 Dec", plannedId="p1")
STR = dict(typeLabel="Strength", source="Logged on phone", name="Strength A · lower", date="2026-12-14", startTime="18:40",
           tiles=[dict(label="Time", value="38 min", sub="plan 40"), dict(label="Sets", value="27 / 28", sub="1 short"),
                  dict(label="TSS", value="32", sub="time × RPE")], planName="Strength A · lower", plannedBy="Coach", plannedId="p2")


# Acceptance: Sharpener from the Week shows the planned version -----------------
@pytest.mark.skipif(not NODE, reason="node not installed")
def test_planned_version():
    h = call("SessionDrawerView.body('planned', %s)" % json.dumps(PLANNED))
    assert "Wed 16 Dec" in h and "Planned · Coach" in h and "Sharpener 4 × 400 m" in h
    for lbl in ("Day", "Duration", "TSS"):
        assert "<i>%s</i>" % lbl in h
    # #2332: day, duration and TSS are plain values, not inputs
    assert 'sd-dayval">Wed 16<' in h and '<span class="sd-num">40</span><span class="sd-unit">min</span>' in h and '~32</span> TSS' in h
    assert "<input" not in h and "<select" not in h
    assert "Coach note" in h and "Keep it crisp." in h
    assert "Sections · plan vs done" in h and "Warm-up" in h
    assert "Fitness signal" not in h
    f = call("SessionDrawerView.footer('planned')")
    order = [f.index(x) for x in ("Skip", "Edit", "Done")]
    assert "Delete" not in f  # #2332: Delete lives in the editor's More menu
    assert order == sorted(order)
    assert "More" not in f


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_planned_editable_in_place_and_coach_readonly():
    h = call("SessionDrawerView.body('planned', %s)" % json.dumps(PLANNED))
    # #2332: read-only for everyone; Edit opens the editor
    assert 'data-sd-field="duration"' not in h and 'data-sd-field="tss"' not in h and 'data-sd-field="day"' not in h
    ro = call("SessionDrawerView.body('planned', %s)" % json.dumps(dict(PLANNED, editable=False)))
    assert 'data-sd-field="duration"' not in ro


# Acceptance: Afternoon Run from the Log ----------------------------------------
@pytest.mark.skipif(not NODE, reason="node not installed")
def test_done_run_version():
    h = call("SessionDrawerView.body('run', %s)" % json.dumps(RUN))
    assert "Thu 10 Dec · 14:57 · from Strava" in h  # #2387: the source shows once, in the date line
    assert "7.15" in h and "1:02:15" in h and "7:56 /km" in h
    assert "Counts for" in h and "Intervals 6 × 2 min" in h and "moved from Wed 9 Dec" in h
    assert 'data-sd-act="unlink"' in h and "Match another plan…" in h
    assert h.count("Strava") == 1 and 'id="sd-name-edit"' in h and "<svg" in h  # #2378: SVG icon replaces the ✎ glyph
    f = call("SessionDrawerView.footer('run')")
    assert "More" in f and "Edit" in f and "Done" not in f and "Skip" not in f


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_done_strength_version():
    h = call("SessionDrawerView.body('strength', %s)" % json.dumps(STR))
    assert "<i>Time</i>" in h and '<span class="sd-num">38</span><span class="sd-unit">min</span>' in h and "plan 40" in h  # #2131: value + unit on one line
    assert "<i>Sets</i>" in h and "27 / 28" in h
    assert "<i>TSS</i>" in h and "32" in h and "32.4" not in h
    assert "Counts for" in h and "planned by Coach" in h


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_header_pager_only_in_log_with_tooltips():
    h = call("SessionDrawerView.header({index:22,total:28})")
    assert "23 of 28" in h
    for lbl in ("Close", "Consult", "Camera"):
        assert 'aria-label="%s' % lbl in h
    assert 'title="' in h
    assert "of" not in call("SessionDrawerView.header(null)").replace("Photo", "").replace("coach", "").replace("Consult: ask the coach about this session", "")


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_number_formats():
    assert call("SessionDrawerView.fmtPace(476)") == "7:56 /km"
    assert call("SessionDrawerView.fmtDur(3735)") == "1:02:15"
    assert call("SessionDrawerView.fmtDay('2026-12-10')") == "Thu 10 Dec"
    assert call("SessionDrawerView.fmtDur(null)") == "—"


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_strength_sections_from_board():
    board = dict(sections=[dict(badge="SUPERSET", badgeStyle="", name="Superset A", meta="3 rounds",
                                rows=[dict(label="A1", name="Split squat", chips=[dict(text="3 × 8 @ 16 kg", status="ok")])])],
                 last3=dict(title="Last 3 times · Back squat", line="30 Nov 4×5 @ 67.5"))
    h = call("SessionDrawerView.strengthBoard(%s)" % json.dumps(board))
    assert "Split squat" in h and "SUPERSET" in h and "3 rounds" in h
    assert "Last 3 times · Back squat" in h


# Structure: one component, old renderers removed -------------------------------
def test_controller_is_single_entry_and_old_drawers_removed():
    assert "global.V2SessionDrawer" in CTRL
    assert not (ROOT / "frontend/js/v2-run-drawer.js").exists()
    strength = READ("frontend/js/v2-strength-drawer.js")
    assert "function renderView" not in strength and "function openView" not in strength
    assert "RunDetailView.render" in CTRL
    for f in ("Skip", "Done"):  # #2332: Delete moved out of the drawer footer
        assert f in READ(VIEW)


def test_wired_into_log_and_week():
    for html in (LOG_HTML, PLAN_HTML):
        assert "session-drawer-view.js" in html and "v2-session-drawer.js" in html and "session-drawer.css" in html
        assert 'id="v2-drawer"' in html
    assert "v2-run-drawer.js" not in LOG_HTML
    card = READ("frontend/js/lib/session-card.js")
    assert "V2SessionDrawer" in card and "V2RunDrawer" not in card
    assert "V2RunDrawer" not in READ("frontend/js/v2-training-log.js")


def test_css_spacing_and_text_size():
    assert "padding: 24px" in CSS or "padding:24px" in CSS
    assert "max-width: 640px" in CSS and "padding: 16px" in CSS
    import re
    sizes = [float(x) for x in re.findall(r"font-size:\s*([\d.]+)px", CSS)]
    assert sizes and min(sizes) >= 11
    assert "position: sticky" in CSS or "position:sticky" in CSS or "flex-shrink: 0" in CSS


def test_week_scrim_and_outline():
    assert "sc--open" in CTRL and "sc--open" in CSS
    assert "v2-drawer-backdrop" in PLAN_HTML


def test_mock_present():
    assert "One drawer, parts shown by context" in MOCK
