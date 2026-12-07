"""V3 UI static contracts: API literals, badges, cleanup, PWA nav."""
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SEASON_JS = (REPO / "frontend/js/v3-season.js").read_text()
TRENDS_JS = (REPO / "frontend/js/v2-training-trends.js").read_text()
COMMON = (REPO / "frontend/js/lib/app-common.js").read_text()
PERF_HTML = (REPO / "frontend/pages/v2-performance.html").read_text()
LOG_JS = (REPO / "frontend/js/v2-training-log.js").read_text()
LOG_HTML = (REPO / "frontend/pages/v2-training-log.html").read_text()
PLAN_HTML = (REPO / "frontend/pages/v2-training-plan.html").read_text()
HOME_JS = (REPO / "frontend/js/v3-home.js").read_text()
SHELL = (REPO / "frontend/js/m/shell.js").read_text()
MSHELL = (REPO / "frontend/pages/m-shell.html").read_text()
EDITOR = (REPO / "frontend/js/v2-session-editor.js").read_text()
README = (REPO / "docs/revamp/README.md").read_text()


def test_v3_api_literals():
    for path in (
        "/api/v2/season/overview",
        "/api/v2/season/ui",
        "/api/season",
        "/api/load-plan",
        "/api/load-plan/preview",
        "/api/load-plan/apply",
        "/api/plan-settings",
        "/api/races",
        "/api/week-draft",
        "/api/week-draft/preview",
    ):
        assert path in SEASON_JS, path
    assert "/api/trends" in TRENDS_JS


def test_season_status_tabs():
    assert "data-v3-tab=\"season\"" in PERF_HTML
    assert "data-v3-tab=\"status\"" in PERF_HTML
    assert "v3-season.js" in PERF_HTML


def test_c_badge_not_checkpoint_for_long_run():
    body = COMMON.split("function raceBadgeKind")[1].split("function ")[0]
    assert "role === \"long_run\"" not in body
    assert 'r.race_type === "checkpoint"' in body


def test_log_shows_every_session():
    assert "var openAll = true" in LOG_JS
    assert 'id="v3-log-review"' in LOG_HTML
    assert "hidden" in LOG_HTML.split('id="v2-chart-section"')[1][:80]


def test_training_week_label():
    assert ">Week<" in PLAN_HTML
    assert "v2-plan-road" in PLAN_HTML and "hidden" in PLAN_HTML


def test_home_next_races_by_date():
    assert "/api/home/revamp" in HOME_JS  # #2064: races come from the one Home payload
    assert "renderRaces" in HOME_JS


def test_pwa_bottom_bar():
    assert "Week" in MSHELL and "Gym" in MSHELL and "Log" in MSHELL and "Body" in MSHELL
    assert "MWeek.mount" in SHELL
    assert "client_mutation_id" in (REPO / "frontend/js/m/store.js").read_text()


def test_old_sessions_open_as_straight_block():
    assert "function ensureBlocks" in EDITOR
    assert "type: 'straight'" in EDITOR


def test_v3_page_map_in_readme():
    assert "v3" in README.lower()
    assert "Season" in README


def test_no_dead_v2_season_road_route_file_served():
    main = (REPO / "backend/main.py").read_text()
    assert "_redirect_season_road" in main
    assert '"/v2/performance/season-road": "v2-season-road.html"' not in main


def test_v3_modules_are_loaded_by_a_page():
    pages = "".join(p.read_text() for p in (REPO / "frontend/pages").glob("*.html"))
    for name in ("v3-season.js", "v3-home.js", "v3-log-review.js", "m/week.js", "m/review.js"):
        assert name in pages, name


def test_served_pages_do_not_load_season_road_js():
    served = [
        REPO / "frontend/pages/v2-home.html",
        REPO / "frontend/pages/v2-performance.html",
        REPO / "frontend/pages/v2-training-plan.html",
        REPO / "frontend/pages/v2-training-log.html",
        REPO / "frontend/pages/v2-training-trends.html",
        REPO / "frontend/pages/v2-settings.html",
    ]
    for path in served:
        assert "v2-season-road.js" not in path.read_text(), path.name


def test_v2_internal_links_are_known_routes():
    import re

    main = (REPO / "backend/main.py").read_text()
    known = {
        "/v2/home",
        "/v2/training/plan",
        "/v2/training/log",
        "/v2/training/trends",
        "/v2/performance",
        "/v2/performance/check-in",
        "/v2/performance/season-road",
        "/v2/components",
        "/v2/settings",
        "/v2/settings/plan",
        "/v2/training/admin",
    }
    hrefs = set()
    for folder in (REPO / "frontend/pages", REPO / "frontend/js"):
        for path in folder.rglob("*"):
            if path.suffix not in {".html", ".js"}:
                continue
            hrefs.update(re.findall(r'href="(/v2/[^"#?]+)', path.read_text(encoding="utf-8")))
    missing = [h for h in sorted(hrefs) if h not in known and f'"{h}"' not in main]
    assert missing == []


def test_move_and_review_ops_are_supported():
    from backend.services.mobile_sync import SUPPORTED_OPS

    assert "move_session" in SUPPORTED_OPS
    assert "review_session" in SUPPORTED_OPS
