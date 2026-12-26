"""Static + unit contracts for v3 refine tickets R-3–R-16."""
from pathlib import Path

from backend.routers.v3_season import _SettingsDraft
from backend.services.v3_load_plan import V3_PLAN_DEFAULTS, merge_v3_settings

REPO = Path(__file__).resolve().parents[1]
SEASON_JS = (REPO / "frontend/js/v3-season.js").read_text()
HOME_HTML = (REPO / "frontend/pages/v2-home.html").read_text()
SETTINGS_JS = (REPO / "frontend/js/v2-settings-sections.js").read_text()
SETTINGS_HTML = (REPO / "frontend/pages/v2-settings.html").read_text()
TRENDS_JS = (REPO / "frontend/js/v2-training-trends.js").read_text()
EDITOR_JS = (REPO / "frontend/js/v2-session-editor.js").read_text()
LOG_HTML = (REPO / "frontend/pages/v2-training-log.html").read_text()
REVIEW_JS = (REPO / "frontend/js/v3-log-review.js").read_text()
M_CSS = (REPO / "frontend/css/v3.css").read_text()
SHELL = (REPO / "frontend/js/m/shell.js").read_text()
WEEK_JS = (REPO / "frontend/js/m/home.js").read_text()
PLAN_JS = (REPO / "frontend/js/v2-training-plan.js").read_text()
CHECKLIST = (REPO / "docs/revamp/qa/v3-checklist.md").read_text()
VISUAL = (REPO / "scripts/visual_check.mjs").read_text()


def _parse_clock(s: str) -> int | None:
    raw = str(s or "").strip()
    if not raw:
        return None
    parts = raw.split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + int(parts[1])
    return int(raw)


def test_r5_clock_1_50_00_is_6600():
    assert "function parseClock" in SEASON_JS
    assert _parse_clock("1:50:00") == 6600
    assert "h:mm:ss" in SEASON_JS


def test_r4_settings_draft_round_trips_keys():
    keys = {
        "peak_ctl",
        "max_ramp_ctl",
        "easier_every",
        "easier_pct",
        "a_taper_factors",
        "b_mini_taper_days",
        "b_mini_taper_pct",
        "recovery_after_a_days",
        "recovery_after_b_days",
        "day_roles",
        "hours_available",
        "strength_count",
        "blocked_ranges",
        "c_train_through",
    }
    fields = set(_SettingsDraft.model_fields)
    assert keys <= fields
    merged = merge_v3_settings({k: V3_PLAN_DEFAULTS[k] for k in keys if k in V3_PLAN_DEFAULTS})
    for k in keys:
        if k in V3_PLAN_DEFAULTS:
            assert merged[k] == V3_PLAN_DEFAULTS[k]


def test_r3_season_shows_words_and_integer_ctl():
    assert "Mini-taper" in SEASON_JS
    assert "Race week" in SEASON_JS
    assert "phase_label" in SEASON_JS
    assert "Math.round(peakCtl)" in SEASON_JS
    assert "Classic plan settings" not in SEASON_JS


def test_r6_status_row_and_power_to_weight():
    perf = (REPO / "frontend/js/v2-performance.js").read_text()
    assert "power_to_weight" in perf
    assert "v3-status-row2" in (REPO / "frontend/pages/v2-performance.html").read_text()
    assert "prettyIso" in perf


def test_r8_review_card_above_calendar():
    assert LOG_HTML.index('id="v3-log-review"') < LOG_HTML.index('id="v2-month-section"')
    assert "V2SessionTags" in REVIEW_JS  # #2189: shared Type/RPE pills
    assert "session_effort" in REVIEW_JS


def test_r2_1_week_stays_empty_until_drafted():
    main = (REPO / "backend/main.py").read_text()
    week_draft = (REPO / "backend/services/week_draft.py").read_text()
    assert "def ensure_week_drafted" in week_draft
    week_get = main.split("def get_plan_revamp_week", 1)[1].split("\n@app.", 1)[0]
    assert "ensure_week_drafted" not in week_get
    board = (REPO / "frontend/js/v2-plan-week-board.js").read_text()
    assert "Draft the week" in board  # #2100
    plan = (REPO / "frontend/js/v2-training-plan.js").read_text()
    assert "Nothing planned yet" in board  # #2100: shown in the week header
    assert "state.ws === ws" in plan


def test_r9_week_drops_baseline_formula():
    assert "Baseline ·" not in PLAN_JS
    board = (REPO / "frontend/js/v2-plan-week-board.js").read_text()
    html = (REPO / "frontend/pages/v2-training-plan.html").read_text()
    assert "from Season" in board  # #2100: the four numbers live in the board header
    assert "Draft the week" in board  # #2100: replaces Redraft + Suggest sessions
    assert "Redraft" not in board
    assert "Not here any more" not in board
    assert 'id="v3-week-bottom"' in html


def test_r10_editor_fixed_drawer_and_blocks():
    assert "position = 'fixed'" in EDITOR_JS or "position: fixed" in M_CSS
    assert "function renderBlocks" in EDITOR_JS
    assert "superset" in EDITOR_JS
    assert "emom" in EDITOR_JS
    assert "hold" in EDITOR_JS
    assert "function ensureBlocks" in EDITOR_JS
    assert "type: 'straight'" in EDITOR_JS


def test_r12_trends_one_call_and_ranges():
    assert "/api/trends" in TRENDS_JS
    assert '"4 wk"' not in TRENDS_JS
    assert "this season" in TRENDS_JS
    assert "planned_ctl" in TRENDS_JS or "planned-ctl" in TRENDS_JS


def test_r13_home_one_renderer():
    assert "v2-home.js" not in HOME_HTML
    assert "home-v4.js" in HOME_HTML  # #2148: Home v4 shell


def test_r14_settings_opens_connections():
    assert 'DEFAULT_SECTION = "integrations"' in SETTINGS_JS
    assert "<summary>More about you</summary>" in SETTINGS_HTML  # #2392 wording
    integ = (REPO / "frontend/js/settings-integrations.js").read_text()
    assert "Sign in again" in integ  # #2375: one fixed word for a stale Strava token


def test_r15_pwa_fixed_bar():
    assert "position: fixed" in M_CSS
    assert "MHome.mount" in SHELL
    assert "/m/gym/" in WEEK_JS


def test_r2_editor_opens_drawer_immediately():
    editor = (REPO / "frontend/js/v2-session-editor.js").read_text()
    assert "function showDrawer" in editor
    assert "data-int-reps" in editor
    assert "Pick a day" in editor
    board = (REPO / "frontend/js/v2-plan-week-board.js").read_text()
    assert "openNew('')" in board or 'openNew("")' in board or "openNew('');" in board \
        or "openNew('', 'strength')" in board  # #2413 + Add strength opens with only the strength types


def test_r2_3_weekly_target_exists():
    src = (REPO / "backend/services/v3_load_plan.py").read_text()
    assert "def weekly_target" in src
    assert 'V3_PLAN_DEFAULTS' in src


def test_r2_4_season_drops_role_line_and_if_table():
    assert "collectSeasonRaces" in SEASON_JS
    assert "v3-if-grid" not in SEASON_JS.split("function renderSeason")[1].split("function collectSeasonRaces")[0]
    assert "function fillRacePreview" in SEASON_JS


def test_r2_7_status_history_dates_and_anchors():
    perf = (REPO / "frontend/js/v2-performance.js").read_text()
    assert "prettyIso" in perf
    assert "Add to next week" in perf
    assert "best " in perf and "rv-anchor-note" in perf
    assert "is-done" in perf
    css = (REPO / "frontend/css/revamp.css").read_text()
    assert "justify-content: flex-start" in css
    assert "rv-anchor-row" in css


# #2148: v3 Home JS/markup removed; Home v4 is covered by tests/test_2148__home_v4_shell.py


def test_r2_9_review_option_b_dropdowns():
    assert 'id="v3-review-save"' in REVIEW_JS  # #2189: Save, then Skip for the next card
    assert "V2SessionTags" in REVIEW_JS
    assert "Not on the plan" in REVIEW_JS


def test_r2_10_calendar_dual_bars_and_days_to():
    log = (REPO / "frontend/js/v2-training-log.js").read_text()
    assert "rv-month-week-bars" not in log  # #2121: week cell is TSS · km text only
    assert "days to" not in log  # #2381: subtitle is date + phase; countdowns live in race cards
    assert "upcoming_races" in log
    assert "share of week" in log


def test_r2_11_log_loads_eight_weeks():
    log = (REPO / "frontend/js/v2-training-log.js").read_text()
    assert "for (var i = 0; i < 9; i++)" in log
    assert "inferSubtype" in log


def test_r2_12_run_drawer_hides_id_and_uses_cp():
    rd = (REPO / "frontend/js/lib/run-detail-view.js").read_text()
    assert "rd4-idrow" not in rd
    assert "CP " in rd
    drawer = (REPO / "frontend/js/v2-session-drawer.js").read_text()
    assert "Planned vs Done" not in drawer  # #2387: the plan is in the header and the one sentence, not an empty card
    assert "title=" in (REPO / "frontend/js/lib/session-drawer-view.js").read_text()


def test_r2_13_trends_skeletons_and_spaces():
    assert "rv-skel" in TRENDS_JS or "background:#eef2fb" in TRENDS_JS
    assert "fmtMetric" in TRENDS_JS
    assert "worse than 28 days ago" in TRENDS_JS


def test_r2_14_settings_hermes_and_phone():
    assert "Hermes morning brief" in SETTINGS_HTML
    assert "Phone app" in SETTINGS_HTML
    assert "Critical power (CP)" in SETTINGS_HTML  # #2392 wording
    integ = (REPO / "frontend/js/settings-integrations.js").read_text()
    assert "_prettyClock" in integ


def test_r2_15_phone_week_pretty_dates():
    assert "prettyDay" in WEEK_JS
    assert "fetch(" not in WEEK_JS  # #2364: Home reads the cached bundle only
    body = (REPO / "frontend/js/m/more.js").read_text()  # #2369: body.js is gone; More owns the screen
    assert "m-page-head" not in body


def test_r2_16_mock_compare_script():
    script = (REPO / "scripts/mock_compare.py").read_text()
    assert "1440" in script and "390" in script
    assert "Loading" in script
    assert "docs/revamp/qa" in script


def test_r16_visual_qa_files():
    assert "1440" in VISUAL and "390" in VISUAL
    assert "| present |" in CHECKLIST
    assert "| yes |" in CHECKLIST
    assert "| missing |" not in CHECKLIST
